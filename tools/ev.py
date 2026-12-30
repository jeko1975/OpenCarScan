"""Tabella dei dati di batteria delle auto elettriche (android/app/src/main/resources/dev/opencarscan/obd/ev.txt), dai file del progetto OBDb.

OBDb (https://github.com/OBDb), licenza CC BY-SA 4.0: la tabella che ne deriva ha la stessa licenza.
Uso: python tools/ev.py <cartella coi file <Marca-Modello>.json>: per ogni repository {"default.json": signalsets/v3/default.json, "tests": {percorso: testo}}.

Le auto di CARS hanno la tabella del loro file. Quelle di MODELS e le marche intere di MAKES la ricevono da proof(): fra tutte le letture del
file si tengono quelle che nelle risposte registrate da auto vere (le loro, o di altri modelli con la stessa centralina) danno numeri credibili.

Formato: una riga "car|nomi|segni" per gruppo di auto uguali (marca|parte del nome del modello; "*" = tutti). Segni: h = vale anche per le ibride,
m = lo stesso nome ce l'hanno anche auto a benzina. Poi le sue letture; se due danno lo stesso valore vale la prima che risponde:
  read|protocollo|richiesta|risposta|indirizzo esteso|comando|VALORE,bit,lunghezza,scala,aggiunta,segno,al contrario;...
"""
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).parent.parent / "android/app/src/main/resources/dev/opencarscan/obd/ev.txt"
# File -> marche e parti del nome del modello, in minuscolo; "=" davanti vuole il nome intero, "^" il suo inizio.
CARS = {
    "Hyundai-IONIQ-5": [("hyundai", "ioniq 5")], "Hyundai-IONIQ-6": [("hyundai", "ioniq 6")], "Hyundai-IONIQ-9": [("hyundai", "ioniq 9")],
    "Hyundai-IONIQ-Electric": [("hyundai", "ioniq")], "Hyundai-Kona-Electric": [("hyundai", "kona")],
    "Kia-EV3": [("kia", "ev3")], "Kia-EV6": [("kia", "ev6")], "Kia-EV9": [("kia", "ev9")], "Kia-Niro-EV": [("kia", "niro")],
    "Volkswagen-ID3": [("volkswagen", "id.3"), ("volkswagen", "id3")], "Volkswagen-ID.4": [("volkswagen", "id.4"), ("volkswagen", "id4"), ("volkswagen", "id.6"), ("volkswagen", "id.7"), ("volkswagen", "id7"), ("škoda", "elroq"), ("skoda", "elroq"),
        ("ford", "explorer ev"), ("ford", "explorer electric"), ("ford", "capri")],
    "Volkswagen-ID5": [("volkswagen", "id.5"), ("volkswagen", "id5")], "Volkswagen-ID-Buzz": [("volkswagen", "buzz")],
    "Volkswagen-e-Golf": [("volkswagen", "golf")], "Volkswagen-e-Up": [("volkswagen", "up")],
    "Cupra-Born": [("cupra", "born"), ("seat", "born")], "Skoda-Enyaq": [("škoda", "enyaq"), ("skoda", "enyaq")], "Audi-Q4-e-tron": [("audi", "q4")],
    "Audi-e-tron-GT": [("audi", "e-tron gt")], "Audi-Q8-e-tron": [("audi", "q8 e-tron")], "Audi-e-tron": [("audi", "^e-tron")],
    "Porsche-Taycan": [("porsche", "taycan")],
    "BMW-i3": [("bmw", "i3")], "BMW-i4": [("bmw", "i4")], "BMW-iX1": [("bmw", "ix1")], "BMW-iX3": [("bmw", "ix3")], "BMW-iX": [("bmw", "=ix")],
    "BYD-Atto-3": [("byd", "atto 3"), ("byd", "yuan plus")], "Chevrolet-Bolt-EUV": [("chevrolet", "bolt euv")], "Chevrolet-Bolt-EV": [("chevrolet", "bolt"), ("opel", "ampera-e"), ("vauxhall", "ampera-e")],
    "Dacia-Spring": [("dacia", "spring")], "Renault-ZOE": [("renault", "zoe")], "Nissan-Leaf": [("nissan", "leaf")], "Nissan-ARIYA": [("nissan", "ariya")],
    "FIAT-500e": [("fiat", "500")], "Ford-Mustang-Mach-E": [("ford", "mach-e")], "Ford-F-150-Lightning": [("ford", "lightning")],
    "MG-MG4": [("mg", "mg4")], "MG-MG5": [("mg", "mg5"), ("mg", "marvel")], "MG-ZS-EV": [("mg", "zs")],
    "Peugeot-e-208": [("peugeot", "208")], "VauxhallOpel-Corsa-e": [("opel", "corsa"), ("vauxhall", "corsa")],
    "Polestar-2": [("polestar", "polestar 2")], "Volvo-XC40-Recharge": [("volvo", "xc40"), ("volvo", "ex40"), ("volvo", "c40"), ("volvo", "ec40")],
    "Subaru-Solterra": [("subaru", "solterra"), ("subaru", "trailseeker"), ("subaru", "uncharted")], "Toyota-bZ4X": [("toyota", "bz4x"), ("toyota", "bz")],
}
# Nomi di CARS che hanno anche auto a benzina.
SHARED = re.compile(r"ioniq$|kona|niro|golf|up|500|208|corsa|zs|xc40")
# File -> segni, auto. Tabelle scelte con le prove. "h" = solo elettriche o ibride (il nome basta), "mh" = anche a benzina.
MODELS = {
    "Audi-A3": ("mh", "audi:a3;audi:q3"), "Audi-A7": ("mh", "audi:a6;audi:a7;audi:a8"), "Audi-Q5": ("mh", "audi:q5"), "Audi-Q7": ("mh", "audi:q7"), "Audi-Q8": ("mh", "audi:q8"),
    "BMW-2-Series-Plug-in-Hybrid": ("mh", "bmw:^2;bmw:serie 2"), "BMW-3-Series": ("mh", "bmw:^3;bmw:serie 3"), "BMW-5-Series": ("mh", "bmw:^5;bmw:serie 5"),
    "BMW-i5": ("h", "bmw:i5;bmw:i7;bmw:ix2"), "BMW-i8": ("h", "bmw:i8"), "BMW-X1": ("mh", "bmw:x1;bmw:x2"), "BMW-X5": ("mh", "bmw:x5"), "BMW-XM": ("h", "bmw:xm"),
    "MINI-Cooper": ("mh", "mini:cooper;mini:hatch;mini:se"), "MINI-Countryman": ("mh", "mini:countryman"), "MINI-Hardtop": ("mh", "mini:hardtop"),
    "Cadillac-CT6": ("mh", "cadillac:ct6"), "Cadillac-LYRIQ": ("h", "cadillac:lyriq;cadillac:optiq;cadillac:vistiq;cadillac:celestiq;chevrolet:equinox ev;chevrolet:blazer ev;honda:prologue;acura:zdx"),
    "Changan-Deepal-S07": ("h", "changan:deepal;changan:s07;changan:s05;changan:l07;deepal:*"), "Chevrolet-Volt": ("h", "chevrolet:volt;holden:volt;opel:ampera;vauxhall:ampera;cadillac:elr"),
    "Cupra-Formentor": ("mh", "cupra:formentor;cupra:terramar"), "Cupra-Leon": ("mh", "cupra:leon;seat:leon"), "Cupra-Tavascan": ("h", "cupra:tavascan"),
    "Seat-Mii-Electric": ("mh", "seat:mii;škoda:citigo;skoda:citigo"), "Volkswagen-Passat": ("mh", "volkswagen:passat"), "Volkswagen-Tayron": ("mh", "volkswagen:tayron"),
    "Porsche-Panamera": ("mh", "porsche:panamera"),
    "Ford-C-Max-Energi": ("mh", "ford:c-max"), "Ford-Focus-Electric": ("mh", "ford:focus"), "Ford-Fusion-Hybrid": ("mh", "ford:fusion"), "Ford-Kuga": ("mh", "ford:kuga;ford:escape"),
    "Ford-Maverick": ("mh", "ford:maverick"), "Ford-Mondeo": ("mh", "ford:mondeo"), "Ford-Transit": ("mh", "ford:transit"), "Lincoln-MKZ": ("mh", "lincoln:mkz"),
    "GAC-Aion-V": ("h", "gac:aion;aion:*;gac aion:*"), "Genesis-GV60": ("h", "genesis:gv60;genesis:electrified"), "Haval-H6-HEV": ("mh", "haval:h6"), "Haval-Jolion-HEV": ("mh", "haval:jolion"),
    "Honda-CR-V-Hybrid": ("mh", "honda:cr-v;honda:accord;honda:civic;honda:fit;honda:jazz;honda:hr-v;honda:zr-v"), "Honda-Insight": ("h", "honda:insight;honda:clarity;honda:prelude"),
    "Hyundai-Elantra": ("mh", "hyundai:elantra;hyundai:avante"), "Hyundai-Kona": ("mh", "hyundai:kona"), "Hyundai-Palisade": ("mh", "hyundai:palisade"), "Hyundai-Santa-Fe-Hybrid": ("mh", "hyundai:santa fe"),
    "Hyundai-Sonata": ("mh", "hyundai:sonata"), "Hyundai-Staria": ("mh", "hyundai:staria"), "Hyundai-Tucson-Hybrid": ("mh", "hyundai:tucson"),
    "Kia-Carnival": ("mh", "kia:carnival"), "Kia-Niro": ("h", "kia:niro"), "Kia-Sorento": ("mh", "kia:sorento"), "Kia-Soul-EV": ("mh", "kia:soul;kia:e-soul"), "Kia-Sportage": ("mh", "kia:sportage"),
    "Jaguar-I-PACE": ("h", "jaguar:i-pace"), "Jeep-Avenger": ("mh", "jeep:avenger"),
    "Lexus-NX": ("mh", "lexus:nx"), "Lexus-RX": ("mh", "lexus:rx"), "Lexus-UX": ("mh", "lexus:ux"), "Lexus-RZ-450e": ("h", "lexus:rz"),
    "Mazda-CX-50": ("mh", "mazda:cx-50"), "Mazda-CX-60": ("mh", "mazda:cx-60;mazda:cx-70;mazda:cx-80;mazda:cx-90"), "Mazda-MX-30": ("h", "mazda:mx-30"),
    "Mercedes-Benz-EQB": ("h", "mercedes-benz:^eq"), "MG-EHS": ("h", "mg:ehs"), "MG-HS": ("mh", "mg:hs"),
    "Peugeot-2008": ("h", "peugeot:e-2008;peugeot:e-308;peugeot:e-408;peugeot:e-3008;peugeot:e-5008;opel:astra electric;opel:astra-e;vauxhall:astra electric"),
    "VauxhallOpel-Mokka": ("mh", "opel:mokka;vauxhall:mokka;peugeot:2008"), "Peugeot-308": ("mh", "peugeot:308;peugeot:408;opel:astra;vauxhall:astra"),
    "Peugeot-3008": ("mh", "peugeot:3008;peugeot:5008;peugeot:508;opel:grandland;vauxhall:grandland;ds:ds 4;ds:ds 7;ds:4;ds:7;citroën:c5;citroen:c5"),
    "Renault-R-5-E-Tech": ("h", "renault:=5;renault:=4;renault:5 e;renault:4 e;renault:r5;renault:r4;renault:renault 5;renault:renault 4;alpine:a290;alpine:a390;nissan:micra e"),
    "Renault-Scenic": ("mh", "renault:scenic;renault:scénic;renault:megane;renault:mégane"),
    "smart-1": ("h", "smart:#1;smart:#3;smart:#5"),
    "Toyota-Prius": ("h", "toyota:prius"), "Toyota-Prius-Prime": ("h", "toyota:prius prime;toyota:prius plug;toyota:prius phv"), "Toyota-Prius-v": ("h", "toyota:prius v;toyota:prius+;toyota:prius α;toyota:aqua;toyota:prius c;lexus:ct"),
    "Toyota-RAV4-Prime": ("h", "toyota:rav4 prime;toyota:rav4 plug;toyota:rav4 phev;toyota:rav4 phv;suzuki:across"), "Toyota-RAV4-Hybrid": ("mh", "toyota:rav4"), "Toyota-Mirai": ("h", "toyota:mirai"),
    "Toyota-Corolla-Hybrid": ("mh", "toyota:corolla;suzuki:swace"), "Toyota-Camry-Hybrid": ("mh", "toyota:camry"), "Toyota-Yaris": ("mh", "toyota:yaris;mazda:2 hybrid;mazda:mazda2 hybrid"),
    "Toyota-C-HR": ("mh", "toyota:c-hr;toyota:crown;toyota:venza;toyota:sienna;toyota:highlander;toyota:grand highlander;toyota:land cruiser;toyota:sequoia;toyota:tundra;toyota:corolla cross;toyota:yaris cross"),
    "Volvo-XC60": ("mh", "volvo:xc60;volvo:xc90;volvo:s60;volvo:s90;volvo:v60;volvo:v90"),
}
# Le altre auto di una marca: tutte le letture della batteria che nelle prove funzionano su qualche suo modello.
MAKES = {
    "Acura": ("mh", "acura"), "Alfa-Romeo": ("mh", "alfa romeo"), "Audi": ("mh", "audi"), "Bentley": ("mh", "bentley"), "BMW": ("mh", "bmw"), "Buick": ("mh", "buick"), "BYD": ("h", "byd;denza"),
    "Cadillac": ("mh", "cadillac"), "Changan": ("mh", "changan"), "Chevrolet": ("mh", "chevrolet"), "Chrysler": ("mh", "chrysler;dodge;ram"), "Citroen": ("mh", "citroën;citroen"), "Cupra": ("mh", "cupra"),
    "Dacia": ("mh", "dacia"), "DS": ("mh", "ds;ds automobiles"), "Fiat": ("mh", "fiat;abarth;lancia"), "Ford": ("mh", "ford"), "GAC": ("mh", "gac"), "Genesis": ("mh", "genesis"), "GMC": ("mh", "gmc"),
    "Haval": ("mh", "haval;great wall;gwm"), "Honda": ("mh", "honda"), "Hyundai": ("mh", "hyundai"), "INFINITI": ("mh", "infiniti"), "Jaguar": ("mh", "jaguar"), "Jeep": ("mh", "jeep"), "Kia": ("mh", "kia"),
    "Lamborghini": ("mh", "lamborghini"), "Land-Rover": ("mh", "land rover"), "Lexus": ("mh", "lexus"), "Lincoln": ("mh", "lincoln"), "Maserati": ("mh", "maserati"), "Mazda": ("mh", "mazda"),
    "Mercedes-Benz": ("mh", "mercedes-benz;mercedes"), "MG": ("mh", "mg;maxus;roewe"), "MINI": ("mh", "mini"), "Nissan": ("mh", "nissan"), "Peugeot": ("mh", "peugeot"), "Polestar": ("h", "polestar"), "Porsche": ("mh", "porsche"),
    "Renault": ("mh", "renault;alpine;mitsubishi"), "Rolls-Royce": ("mh", "rolls-royce"), "SEAT": ("mh", "seat"), "Skoda": ("mh", "škoda;skoda"), "smart": ("mh", "smart"),
    "Suzuki": ("mh", "suzuki"), "Toyota": ("mh", "toyota;daihatsu"), "VauxhallOpel": ("mh", "opel;vauxhall"), "Volkswagen": ("mh", "volkswagen"), "Volvo": ("mh", "volvo"),
}
BY_METRIC = {"stateOfCharge": "SOC", "stateOfHealth": "SOH", "tractionBatteryVoltage": "VOLTAGE", "tractionBatteryCurrent": "CURRENT",
             "electricRange": "RANGE", "speed": "SPEED", "odometer": "ODOMETER"}
UNITS = {"SOC": {"percent": 1}, "SOH": {"percent": 1}, "VOLTAGE": {"volts": 1}, "CURRENT": {"amps": 1}, "TEMP": {"celsius": 1}, "TEMP_MAX": {"celsius": 1},
         "TEMP_MIN": {"celsius": 1}, "CELL_MAX": {"volts": 1}, "CELL_MIN": {"volts": 1}, "RANGE": {"kilometers": 1, "miles": 1.609344},
         "SPEED": {"kilometersPerHour": 1, "milesPerHour": 1.609344}, "ODOMETER": {"kilometers": 1, "miles": 1.609344}}
# Formule che non tornano o valori che non sono quello che dice il nome.
SKIP = {"51E0", "1802", "4803", "9284"}
ORDER = list(UNITS)
# Correzioni alle formule di OBDb: (richiesta, valore) -> file, riga. L'autonomia di 2AB6 e' nell'unita' del quadro (lo dice OBDb per la Born e
# lo usa cosi' WiCAN): qui km. La temperatura massima delle elettriche Volvo e Polestar e' un byte solo: letta su due dava -49,6 °C in tutte le
# 24 risposte registrate (SenseiIssei/Caruspex, tools/gen_obdb.py).
FIX = {("2AB6", "RANGE"): (None, "RANGE,{bix},16,1,0,0,0"), ("4945", "TEMP_MAX"): (("Polestar-2", "Volvo-XC40-Recharge"), "TEMP_MAX,16,8,1,-40,0,0")}
# Ibride con gli stessi nomi delle elettriche ma i dati in altri punti: vanno prima. Dai file OBDb Hyundai-IONIQ-Hybrid, -PlugIn-Hybrid e Volvo-XC40.
FIRST = """car|hyundai:ioniq plug;hyundai:ioniq phev;hyundai:ioniq hybrid;hyundai:ioniq hev;kia:niro plug;kia:niro phev
read|6|7E4|7EC||2101|CURRENT,80,16,0.1,0,1,0;VOLTAGE,96,16,0.1,0,0,0;TEMP_MAX,112,8,1,0,1,0;TEMP_MIN,120,8,1,0,1,0;CELL_MAX,184,8,0.02,0,0,0;CELL_MIN,200,8,0.02,0,0,0
read|6|7E4|7EC||2105|SOC,304,8,0.5,0,0,0;SOH,280,16,0.1,0,0,0
car|volvo:xc40 t4;volvo:xc40 t5
read|7|1DD01635|1EC6AE80||224801|SOC,0,16,0.002,0,0,0
read|7|1DD01635|1EC6AE80||224802|CURRENT,0,16,0.02,0,1,0
read|7|1DD01635|1EC6AE80||224803|VOLTAGE,0,16,0.01,0,0,0
read|7|1DD01635|1EC6AE80||22491B|TEMP,0,16,0.01,-50,0,0
read|7|1DD01635|1EC6AE80||224945|TEMP_MAX,8,16,0.01,-50,0,0
"""
# Auto che OBDb non ha. Gruppo Geely: la centralina della batteria (BECM) sta a 1DD01635 anche su Volvo e Polestar. Formule da
# aciseau/geely-ex5-obd-mqtt-gateway (EX5) e ifmeidan/ex-30-driver-display (EX30), tutti e due MIT, d'accordo fra loro su 4801-4803.
# Sulle ibride EM-i nessuno le ha ancora verificate: lo stesso indirizzo risponde sulla Volvo XC60 plug-in (meatpiHQ/wican-fw).
BECM = "read|7|1DD01635|1EC6AE80||22"
# La Starray EM-i in altri mercati e' la EX5 o E5 EM-i, la (Galaxy) Starship 7 EM-i o la Proton e.MAS 7 PHEV; EX5, E5 ed e.MAS 7 da sole sono l'elettrica. "Starray" da sola no: c'e' anche a benzina.
EXTRA = "car|geely:em-i;geely:em i;geely:emi;geely:starship 7;geely:starray phev;geely:starray hybrid;geely:ex5 phev;geely:ex5 hybrid;geely:e5 phev;geely:e5 hybrid;geely:ex5;geely:e5;geely galaxy:em-i;geely galaxy:starship 7;geely galaxy:e5;proton:e.mas 7 phev;proton:emas 7 phev;proton:e.mas 7;proton:emas 7;volvo:ex30\n" + "".join(BECM + r + "\n" for r in (
    "4801|SOC,0,16,0.002,0,0,0", "4802|CURRENT,0,16,0.1,-1638.4,0,0", "4803|VOLTAGE,0,16,0.01,0,0,0", "4907|CELL_MAX,8,16,0.001,0,0,0",
    "4908|CELL_MIN,8,16,0.001,0,0,0", "491B|TEMP,0,16,0.01,-50,0,0", "4945|TEMP_MAX,8,16,0.01,-50,0,0", "DD01|ODOMETER,0,24,1,0,0,0", "EE06|SOH,0,16,0.02,0,0,0"))


def extra(names, flag, *rows):
    """Una tabella scritta a mano: righe "protocollo|richiesta|risposta|esteso|comando|valori"."""
    return f"car|{names}|{flag}\n" + "".join(f"read|{r}\n" for r in rows)


# Auto che OBDb non ha o ha senza la batteria. Indirizzi e formule, riscritti nel nostro formato, da meatpiHQ/wican-fw (GPL-3.0) e, dove detto,
# da altri. Nessuna di queste risposte e' nell'archivio di OBDb: le ha provate chi le ha scritte, non noi.
EXTRA += (
    # Stessa architettura (SEA) e stessa centralina della EX5.
    extra("zeekr:*;lynk & co:*;polestar:polestar 4;polestar:=4", "h", *(l[5:] for l in EXTRA.splitlines() if l.startswith("read")))
    + extra("geely:geometry", "h", "6|7E2|7EA||224B35|SOC,0,16,0.1,0,0,0")
    # Audi e Porsche su base PPE: come OBDb/Audi-Q6-e-tron (tensione e temperature provate), la carica da WiCAN.
    + extra("audi:q6 e-tron;audi:sq6;audi:a6 e-tron;audi:s6 e-tron;porsche:macan electric;porsche:macan ev;porsche:macan e", "h", "7|17FC007B|17FE007B||22028C|SOC,0,8,0.4,0,0,0",
            "7|17FC007B|17FE007B||221E3B|VOLTAGE,0,16,0.0625,0,0,0", "7|17FC007B|17FE007B||221E0E|TEMP_MAX,0,16,0.00390625,-100,0,0", "7|17FC007B|17FE007B||221E0F|TEMP_MIN,0,16,0.00390625,-100,0,0")
    + extra("chevrolet:silverado ev;gmc:sierra ev;gmc:hummer;hummer:*", "h", "7|14DACBF1|142AF1CB||2227C6|SOC,0,16,0.00152590219,0,0,0", "7|18DACBF1|18DAF1CB||2227C6|SOC,0,16,0.00152590219,0,0,0")
    + extra("ora:*;gwm:ora;great wall:ora", "h", "6|78A|7CA||22D062|SOC,0,16,0.1,0,0,0")
    + extra("xpeng:*", "h", "6|704|784||221109|SOC,0,16,0.1,0,0,0", "6|704|784||22011A|SOH,0,16,0.1,0,0,0", "6|704|784||221101|VOLTAGE,0,16,0.1,0,0,0", "6|704|784||221103|CURRENT,0,16,0.5,-1600,0,0",
            "6|704|784||221107|TEMP_MAX,0,8,1,-40,0,0", "6|704|784||221108|TEMP_MIN,0,8,1,-40,0,0", "6|704|784||221105|CELL_MAX,0,16,0.001,0,0,0", "6|704|784||221106|CELL_MIN,0,16,0.001,0,0,0")
    + extra("kgm:torres;ssangyong:torres", "mh", "6|7E0|7E8||22FD0D|SOC,24,16,0.1,0,0,0")
    + extra("maxus:edeliver;maxus:e deliver;maxus:euniq;maxus:t90;maxus:ev30;maxus:eg10", "mh", "6|7E3|7EB||22E002|SOC,0,8,1,0,0,0")
    + extra("mazda:ez-6;mazda:6e;mazda:mazda6e;mazda:cx-6e", "h", "6|7E2|7EA||22F1AF|SOC,0,16,0.1,0,0,0")
    + extra("renault:twizy", "h", "6|79B|7BB||2103|SOC,176,16,0.01,0,0,0")
    + extra("renault:kangoo;renault:fluence", "mh", "6|7E4|7EC||222002|SOC,0,16,0.02,0,0,0", "6|7E4|7EC||223206|SOH,0,8,1,0,0,0", "6|7E4|7EC||223203|VOLTAGE,0,16,0.2,0,0,0", "6|7E4|7EC||223204|CURRENT,0,16,0.25,-8192,0,0",
            "6|7E4|7EC||222001|TEMP,0,8,1,-40,0,0", "6|7E4|7EC||223451|RANGE,0,16,1,0,0,0", "7|18DADBF1|18DAF1DB||229002|SOC,0,16,0.01,0,0,0", "7|18DADBF1|18DAF1DB||229005|VOLTAGE,0,16,0.1,0,0,0")
    # Queste sono in OBDb, ma senza risposte registrate; della smart la carica la legge uguale anche WiCAN.
    + extra("fisker:*", "h", "6|7E1|7E9||222050|SOC,0,16,0.1,0,0,0", "6|7E1|7E9||222003|VOLTAGE,0,16,0.1,0,0,0")
    + extra("smart:fortwo;smart:forfour;smart:eq", "mh", "6|79B|7BB||2107|VOLTAGE,64,16,0.015625,0,0,0;CURRENT,80,16,-0.03125,0,1,0", "6|79B|7BB||2108|SOC,48,16,0.0625,0,0,0", "6|79B|7BB||2161|SOH,64,8,0.5,0,0,0",
            "6|79B|7BB||2104|TEMP,32,16,0.015625,0,1,0;TEMP_MAX,16,16,0.015625,0,1,0;TEMP_MIN,0,16,0.015625,0,1,0")
    + extra("nissan:qashqai;nissan:x-trail", "mh", "7|18DADBF1|18DAF1DB||22CF05|VOLTAGE,0,16,0.01,0,0,0", "7|18DADBF1|18DAF1DB||22CF08|CURRENT,0,16,0.05,-1600,0,0")
    # i-MiEV e gemelle; per l'Outlander fino al 2021 anche nisitmatrixsoft/esp32-obd2-phev, che ha provato i byte sull'auto.
    + extra("mitsubishi:i-miev;mitsubishi:imiev;citroën:c-zero;citroen:c-zero;peugeot:ion", "h", "6|761|762||2101|SOC,0,8,0.5,-5,0,0")
    + extra("mitsubishi:outlander;mitsubishi:eclipse cross", "mh", "6|761|762||2101|SOC,8,8,0.5,-5,0,0;VOLTAGE,64,16,0.1,0,0,0;CELL_MAX,16,16,0.001,0,0,0;CELL_MIN,40,16,0.001,0,0,0",
            "7|18DADBF1|18DAF1DB||220375|SOC,8,8,0.5,0,0,0", "7|18DADBF1|18DAF1DB||2201D1|SOC,8,8,0.64,-19.2,0,0")
    # juanludetoledo/LeapBat-SOH: provato sulla B05, chiuso su C10 (fino al 2026) e B10.
    + extra("leapmotor:*", "h", "6|722|72A||2201F1|SOC,0,16,0.1,0,0,0", "6|722|72A||2201F2|SOH,0,16,0.1,0,0,0", "6|722|72A||2201FE|VOLTAGE,0,24,0.001,0,0,0", "6|722|72A||2201A0|VOLTAGE,0,32,0.001,0,0,0",
            "6|722|72A||2201B2|CURRENT,0,32,0.001,0,1,0", "6|722|72A||2201A2|CELL_MAX,0,16,0.001,0,0,0", "6|722|72A||2201A1|CELL_MIN,0,16,0.001,0,0,0", "6|722|72A||2201A6|TEMP_MAX,0,8,1,0,1,0", "6|722|72A||2201A5|TEMP_MIN,0,8,1,0,1,0")
)
# Da aggiungere alle marche, prima delle letture scelte con le prove. BYD: WiCAN. Le ibride plug-in di origine Fiat e Chrysler (4xe, Pacifica)
# hanno la batteria a 44: OBDb ne ha le formule ma nessuna risposta registrata.
FCA = ["read|7|18DA44F1|18DAF144||22" + r for r in ("A010|SOC,24,8,0.3921568627,0,0,0", "A011|VOLTAGE,0,16,0.1,0,0,0", "A00A|CURRENT,0,16,0.05,-1638.4,0,0", "A029|SOH,0,16,0.00152590219,0,0,0")]
MORE = {**dict.fromkeys(("Alfa-Romeo", "Chrysler", "Fiat", "Jeep", "Maserati"), FCA), "BYD": ["read|" + r for r in ("6|7E7|7EF||221FFC|SOC,0,16,0.01,0,0,1", "6|7E7|7EF||220008|VOLTAGE,0,16,1,0,0,1", "6|7E7|7EF||220009|CURRENT,0,16,0.1,-500,0,1")]}
# Per tutte le altre: il PID standard 9A (SAE J1979-DA: tensione e corrente della batteria di trazione), chiesto a chi di solito lo ha.
LAST = "car|*:*|mh\n" + "".join(f"read|{a}||019A|VOLTAGE,16,16,0.015625,0,0,0;CURRENT,32,16,0.1,0,1,0\n" for a in ("6|7E0|7E8", "6|7E2|7EA", "6|7E4|7EC", "6|7E5|7ED", "7|18DA10F1|18DAF110", "7|18DADBF1|18DAF1DB"))


def kind(s):
    n = s["name"].lower()
    k = BY_METRIC.get(s.get("suggestedMetric"))
    if k:
        return None if k == "RANGE" and "reserve" in n else k
    if re.search(r"\bid\b|number|sensor|module|coolant|inlet|intake|sum|limit|stop|deviation|difference|position|index|time", n):
        return None
    high, low = re.search(r"max|highest", n), re.search(r"min|lowest", n)
    if re.search(r"cell", n) and "volt" in n:
        return "CELL_MAX" if high else "CELL_MIN" if low else None
    if "temp" in n and re.search(r"batter|cell|\bhv\b", n) and not re.search(r"12.?v|auxiliary|starter", n):
        return "TEMP_MAX" if high else "TEMP_MIN" if low else "TEMP" if "average" in n else None


def address(c):
    """(protocollo, richiesta, risposta, indirizzo esteso) nel formato dell'ELM327: CAN a 11 bit o a 29."""
    h, r = c["hdr"], c.get("rax", "")
    if h == "7DF":  # a tutte: qui solo a quella che risponde
        h = f"{int(r, 16) - 8:03X}"
    if len(h) == 3:
        if not r and h.startswith("7E"):
            r = f"{int(h, 16) + 8:03X}"
        return ("6", h, r, c.get("eax", "")) if len(r) == 3 else None
    if h.startswith("DA"):
        return "7", f"18{h}F1", f"18DAF1{h[2:]}", ""
    if len(h) == 4 and "tst" in c and len(r) >= 6:
        pri = c.get("pri", "17")
        return "7", pri + h + c["tst"], (r if len(r) == 8 else pri + r), ""


def reads(file):
    best = {}
    for i, c in enumerate(json.loads(json.loads(file.read_text(encoding="utf-8"))["default.json"])["commands"]):
        (service, what), = c["cmd"].items()
        a = address(c)
        if not a or service not in ("21", "22") or what in SKIP:
            continue
        for s in c["signals"]:
            k, f = kind(s), s["fmt"]
            if not k or f.get("unit") not in UNITS[k] or "map" in f or f["len"] > 32:
                continue
            to = UNITS[k][f["unit"]]
            scale, add = f.get("mul", 1) / f.get("div", 1) * to, f.get("add", 0) * to
            if abs(add) > 2000 or k == "ODOMETER" and scale < 0.01:
                continue
            n = s["name"].lower()
            # Prima quelli confermati, la carica che si legge sul quadro, la centralina della batteria.
            score = (c.get("dbg") is True, k == "SOC" and not re.search("display|dash", n), "alternate" in n or "motor electronics" in n, "calculated" in n, i)
            line = f"{k},{f.get('bix', 0)},{f['len']},{scale:.10g},{add:.10g},{int(f.get('sign', False))},{int(f.get('blsb', False))}"
            files, fixed = FIX.get((what, k), ((), ""))
            if files is None or file.stem in files:
                line = fixed.format(bix=f.get("bix", 0))
            if k not in best or score < best[k][0]:
                best[k] = score, a, service + what, line
    out = {}
    for k in ORDER:
        if k in best:
            out.setdefault((best[k][1], best[k][2]), []).append(best[k][3])
    if not {"SOC", "VOLTAGE"} & set(best):
        return None
    return [f"read|{'|'.join(a)}|{cmd}|{';'.join(v)}" for (a, cmd), v in sorted(out.items(), key=lambda x: x[0])]



# ---- tabelle scelte con le prove ----

# Entro questi limiti un numero e' credibile per una batteria di trazione.
TIGHT = {"SOC": (1, 100), "SOH": (50, 105), "VOLTAGE": (100, 900), "CURRENT": (-600, 600), "CELL_MAX": (2.5, 4.35), "CELL_MIN": (2.5, 4.35),
         "TEMP": (-25, 60), "TEMP_MAX": (-25, 60), "TEMP_MIN": (-25, 60), "RANGE": (1, 800)}
MANY = {"SOC": 4, "VOLTAGE": 4, "CURRENT": 3, "SOH": 3}  # letture diverse dello stesso valore, le altre 2
NOT_TRACTION = re.compile(r"\bpack \d|remaining battery capacity|12.?v|starter|seat|secondary", re.I)
# Stessi byte, due formule in OBDb: 0,1 V sulle ibride 308 e Astra, 1/16 sulle elettriche (cosi' anche meatpiHQ/wican-fw).
PSA_V, PSA_TENTHS = "22D815", {"Peugeot-308"}
# Gruppo Volkswagen: gli stessi DID cambiano formato con gli anni. Qui tutti: solo uno alla volta da' un numero credibile o ha i byte giusti,
# e vale il primo che riesce. La tensione no: 0,25 V sulle auto piccole (MQB), 0,1 sulle grandi (MLB), dove a 0,25 una 48 V sembrerebbe di trazione.
VAG = {"Audi", "Bentley", "Cupra", "Lamborghini", "Porsche", "SEAT", "Skoda", "Volkswagen"}
VAG_TENTHS = {"Audi", "Audi-A7", "Audi-Q5", "Audi-Q7", "Audi-Q8", "Bentley", "Lamborghini", "Porsche", "Porsche-Panamera", "Volkswagen-Touareg"}
VAG_LINES = {"221E3D": ("0,32,0.01,-1500,0,0", "0,24,0.01,-1500,0,0", "0,16,0.25,-511,0,0"),
             **dict.fromkeys(("221E33", "221E34"), ("0,16,0.000244140625,0,0,0", "0,16,0.001,0,0,0", "0,16,0.0001,0,0,0")),
             **dict.fromkeys(("221E0E", "221E0F"), ("0,16,0.015625,0,1,0", "0,8,1,-100,0,0"))}
# Hyundai e Kia: OBDb chiama temperatura della batteria anche un byte del servosterzo.
STEERING = "7D4"
# La tensione di questa tabella non e' provata: niente, piuttosto che un numero sbagliato.
NO_VOLTAGE = {"Peugeot-3008"}
# Centralina della batteria di Volvo, Polestar e gruppo Geely: la tensione, che OBDb legge in due modi, e' quella di EXTRA.
BECM_V = ("7", "1DD01635", "1EC6AE80", ""), "224803", "VOLTAGE,0,16,0.01,0,0,0"


class Proofs:
    """Le risposte registrate di tutto l'archivio, lette col codice dell'app (windows/elm.py)."""

    def __init__(self, folder):
        sys.path.insert(0, str(Path(__file__).parent.parent / "windows"))
        import centraline
        import elm
        self.elm, self.field, self.tables = elm, centraline.Field, elm.TABLES
        self.answers, self.signals = defaultdict(lambda: defaultdict(list)), {}
        for f in sorted(folder.glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if "default.json" in d:
                try:
                    self.signals[f.stem] = [x for c in json.loads(d["default.json"]).get("commands", []) for x in self.command(c)]
                except json.JSONDecodeError:
                    continue
            for path, text in d.get("tests", {}).items():
                if "/commands/" in path:
                    self.test(f.stem, path.rsplit("/", 1)[-1][:-5], text)

    @staticmethod
    def command(c):
        (service, what), = c["cmd"].items()
        if service not in ("21", "22") or what in SKIP or c["hdr"] == "7DF" and not c.get("rax"):
            return
        a = address(c)
        for s in c["signals"] if a and a[1] != STEERING else ():
            k, f = kind(s), s["fmt"]
            if k in TIGHT and f.get("unit") in UNITS[k] and "map" not in f and f["len"] <= 32 and not NOT_TRACTION.search(s["name"]):
                to = UNITS[k][f["unit"]]
                line = f"{k},{f.get('bix', 0)},{f['len']},{f.get('mul', 1) / f.get('div', 1) * to:.10g},{f.get('add', 0) * to:.10g},{int(f.get('sign', False))},{int(f.get('blsb', False))}"
                yield k, a, service + what, line, bool(re.search("display|dash", s["name"].lower()))

    def test(self, name, ident, text):
        ident, _, more = ident.partition("|")
        p, more = ident.split("."), dict(x.split("=") for x in more.split(",") if "=" in x)
        h, r, cmd, ext = p[0], p[1] if len(p) > 2 else "", p[-1], more.get("e", "")
        if cmd[:2] not in ("21", "22"):
            return
        if h == "7DF":
            h = f"{int(r, 16) - 8:03X}" if r else h
        elif len(h) == 4:
            h = f"{more.get('p', '18')}{h}F1" if h.startswith("DA") else more.get("c", more.get("p", "17")) + h + more.get("ta", "")
        size = len(cmd) // 2
        for block in re.split(r"(?m)^- ", text)[1:]:
            lines = [l.strip().replace(" ", "").upper() for l in block.partition("response:")[2].replace("|-", "").replace("|", "").splitlines()]
            lines = [l.strip("\"'") for l in lines if re.fullmatch("[0-9A-F]+", l.strip("\"'"))]
            n = 3 if len(h) == 3 else 8
            if data := self.join([l[n + (2 if ext else 0):] for l in lines]):
                if data[0] == int(cmd[:2], 16) + 0x40 and data[1:size].hex().upper() == cmd[2:]:
                    self.answers[h, ext, cmd][name].append(data[size:])

    @staticmethod
    def join(frames):
        """I byte di una risposta ISO-TP di una centralina sola."""
        out, length = b"", 0
        for f in frames:
            b = bytes.fromhex(f[:len(f) // 2 * 2])
            if b and b[0] >> 4 == 0:
                return b[1:1 + b[0]]
            if len(b) > 1 and b[0] >> 4 == 1:
                out, length = b[2:], (b[0] & 15) << 8 | b[1]
            elif b and b[0] >> 4 == 2:
                out += b[1:]
        return out[:length]

    def score(self, a, cmd, line, only=None):
        """(quanti credibili su dieci, corrente tipica in negativo, quanti) nelle risposte registrate; None se non ce ne sono."""
        k, b, size, scale, add, signed, little = line.split(",")
        f = self.field("EV_" + k, int(b), int(size), float(scale), float(add), signed == "1", little == "1")
        got = [self.tables.decode(f, d) for name, all_ in self.answers.get((a[1], a[3], cmd), {}).items() if only in (None, name) for d in all_]
        if not got:
            return None
        ok = [v for v in got if v is not None and TIGHT[k][0] <= v <= TIGHT[k][1]]
        if k == "CURRENT" and len(got) > 1 and len(set(got)) == 1 and ok and abs(ok[0]) > 60:
            ok = []  # sempre lo stesso numero grande: non c'e' una batteria
        # Fra due formule per gli stessi byte la corrente giusta e' la piu' vicina a zero: le auto si provano quasi sempre da ferme.
        return round(len(ok) / len(got), 1), -statistics.median(map(abs, ok)) if k == "CURRENT" and ok else 0, len(ok)

    def best(self, name, electric=False, whole=False):
        """{valore: [(indirizzo, richiesta, riga, provata su quest'auto)]}, dalla migliore. [whole] = marca intera."""
        found, lines = defaultdict(dict), defaultdict(set)
        for k, a, cmd, line, shown in self.signals[name]:
            if k == "RANGE" and not electric:
                continue  # sulle ibride e' quella della benzina
            if cmd == PSA_V:
                line = f"VOLTAGE,0,16,{0.1 if name in PSA_TENTHS else 0.0625},0,0,0"
            if cmd == "221E3B" and makes_of(name) in VAG:
                line = f"VOLTAGE,0,16,{0.1 if name in VAG_TENTHS else 0.25},0,0,0"
            own, every = self.score(a, cmd, line, name), self.score(a, cmd, line)
            if not every or every[0] < 0.2 or own and own[0] < 0.2:
                continue
            lines[k, a, cmd].add((every[0], line))
            mine = bool(own and own[2])
            q = (mine, own[0] if own else 0, every[0] >= 0.5, (own or every)[1], (own or every)[2], every[2])
            if (a, cmd) not in found[k] or q > found[k][a, cmd][0]:
                found[k][a, cmd] = q, line, shown
        out = {}
        for k, v in found.items():
            if whole and k not in ("SOC", "VOLTAGE") and makes_of(name) not in VAG:
                # Due formule credibili per gli stessi byte e nessun modello che dica quale: meglio niente.
                v = {x: y for x, y in v.items() if len({l for n, l in lines[(k, *x)] if n >= 0.4}) < 2}
            s = sorted(v.items(), key=lambda x: (x[1][0][0], x[1][0][2], x[1][0][1], k == "SOC" and x[1][2], x[1][0][4]), reverse=True)
            mine = [x for x in s if x[1][0][0]]
            out[k] = [(a, cmd, q[1], q[0][0]) for (a, cmd), q in (mine[:3] + [x for x in s if x not in mine][:1] if mine else s)[:MANY.get(k, 2)]]
        return out

    def reads(self, name, make=None, electric=False):
        t = self.best(name, electric, make is None)
        here = {a for v in t.values() for a, *_ in v}
        # Quello che manca e la stessa centralina da' su altre auto della marca.
        for k, v in (self.best(make, electric, True) if make else {}).items():
            if k not in t and (some := [x for x in v if x[0] in here]):
                t[k] = some[:1]
        if BECM_V[0] in here:
            t["VOLTAGE"] = [x for x in t.get("VOLTAGE", []) if x[0] != BECM_V[0]] + [(*BECM_V, False)]
        if name in NO_VOLTAGE:
            t.pop("VOLTAGE", None)
        if not {"SOC", "VOLTAGE"} & set(t):
            return None
        out, turn = defaultdict(list), {}
        for k in ORDER:
            for i, (a, cmd, line, _) in enumerate(t.get(k, [])):
                if cmd in VAG_LINES and makes_of(name) in VAG:
                    line = ";".join(f"{k},{x}" for x in VAG_LINES[cmd])
                out[a, cmd].append(line)
                turn[a, cmd] = min(turn.get((a, cmd), 9), i)
        return [f"read|{'|'.join(a)}|{cmd}|{';'.join(v)}" for (a, cmd), v in sorted(out.items(), key=lambda x: turn[x[0]])]


def makes_of(name):
    return max((m for m in MAKES if name.lower().startswith(m.lower())), key=len, default=None)


def main(folder):
    proofs, groups = Proofs(folder), {}
    for name, cars in CARS.items():
        r = reads(folder / f"{name}.json")
        for flag in ("", "m"):
            some = [c for c in cars if bool(SHARED.match(c[1])) == bool(flag)]
            if r and some:
                groups.setdefault((flag, *r), []).extend(some)
    text = "# Generato da tools/ev.py dai dati di OBDb (https://github.com/OBDb), CC BY-SA 4.0; piu' le auto di FIRST e EXTRA. Non modificare a mano.\n"
    text += FIRST
    car = lambda names, flag: "car|" + names + (f"|{flag}" if flag else "") + "\n"
    for (flag, *r), cars in groups.items():
        text += car(";".join(f"{a}:{b}" for a, b in cars), flag) + "\n".join(r) + "\n"
    text += EXTRA
    # Prima i nomi piu' lunghi: "yaris cross" non e' una "yaris".
    models = []
    for name, (flag, cars) in MODELS.items():
        r = proofs.reads(name, makes_of(name), electric=flag == "h")
        assert r, name
        models += [(-len(c.partition(":")[2]), c, flag, tuple(r)) for c in cars.split(";")]
    text += tables(sorted(models, key=lambda m: m[0]), car)
    for name, (flag, cars) in MAKES.items():
        r = proofs.reads(name)
        if not r:
            print("niente per la marca", name)
            continue
        text += car(";".join(f"{m}:*" for m in cars.split(";")), flag) + "\n".join(MORE.get(name, []) + r) + "\n"
    text += LAST
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text.count("\ncar|"), "tabelle,", len(text), "byte")


def tables(models, car):
    """Le auto con le stesse letture insieme, se nessun nome piu' corto e' gia' passato avanti."""
    groups = {}
    for _, c, flag, r in models:
        groups.setdefault((flag, r), []).append(c)
    # L'ordine lo decide il nome piu' corto del gruppo: un gruppo coi nomi lunghi e corti insieme non puo' coprire quello di un altro.
    out, left = "", [m[1:] for m in models]
    while left:
        c, flag, r = left.pop(0)
        same = [c]
        for x in list(left):
            if x[1:] == (flag, r) and not any(shadow(x[0], y[0]) for y in left[:left.index(x)] if y[1:] != (flag, r)):
                same.append(x[0])
                left.remove(x)
        out += car(";".join(same), flag) + "\n".join(r) + "\n"
    return out


def shadow(short, long):
    """[short] prenderebbe anche un'auto di nome [long]?"""
    (a, x), (b, y) = short.split(":", 1), long.split(":", 1)
    return a == b and (x == "*" or y.lstrip("^=").startswith(x.lstrip("^=")))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

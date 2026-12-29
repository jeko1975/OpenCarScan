"""Avvisi sui valori fuori dai limiti e sui codici nuovi. Le stesse regole di ObdAlerts.kt."""
from elm import PIDS

NEED = 3  # letture di fila: una sola sbagliata non suona
BACK = 0.03  # per riarmarsi il valore deve rientrare di almeno questa parte del limite
KEY = {p["pid"]: p["id"] for p in PIDS}


class Gate:
    def __init__(self):
        self.count, self.armed, self.known = {}, {}, None

    def feed(self, read, codes, limits):
        """Avvisi nuovi: [id, valore, limite, "low" o "high"] oppure ["code", codice]. [limits]: id -> [minimo, massimo]."""
        out = []
        for _, pid, v in read:
            i = KEY.get(pid)
            for side, limit in zip(("low", "high"), limits.get(i) or ()):
                k = i, side
                if limit is None:
                    self.count.pop(k, None)
                    self.armed.pop(k, None)
                    continue
                past = limit - v if side == "low" else v - limit
                if past > 0:
                    self.count[k] = self.count.get(k, 0) + 1
                    if self.count[k] >= NEED and self.armed.get(k, True):
                        self.armed[k] = False
                        out.append([i, v, limit, side])
                else:
                    self.count[k] = 0
                    if -past >= abs(limit) * BACK:
                        self.armed[k] = True
        if codes is not None:
            if self.known is not None:
                out += [["code", c] for c in codes if c not in self.known]
            self.known = {*(self.known or ()), *codes}
        return out

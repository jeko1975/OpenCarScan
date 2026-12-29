"""OpenCarScan per Windows: la finestra (WebView2, gia' dentro Windows) e il server locale che la serve."""
import ctypes
import os
import sys
import threading
from pathlib import Path

import webview

import server
from garage import read_json, write_json

NAME = "OpenCarScan"
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA = Path(os.environ.get("OPENCARSCAN_DATI") or Path(os.environ["LOCALAPPDATA"]) / NAME)
MILES = {"US", "GB", "LR", "PR", "GU", "VI", "AS", "MP"}
FAHRENHEIT = "US PR GU VI AS MP UM BS BZ KY PW FM MH LR".split()


def windows_language():
    """Lingua e paese impostati in Windows: ("it", "IT")."""
    k = ctypes.windll.kernel32
    b = ctypes.create_unicode_buffer(85)
    lang = b.value[:2] if k.GetUserDefaultLocaleName(b, 85) else "en"
    g = ctypes.create_unicode_buffer(8)
    region = g.value if k.GetUserDefaultGeoName(g, 8) else b.value.rpartition("-")[2]
    lang = os.environ.get("OPENCARSCAN_LINGUA") or lang
    return lang if lang in ("it", "fr", "de", "es") else "en", region


def already_open():
    """Un adattatore parla con un programma solo: la seconda finestra porta davanti la prima."""
    ctypes.windll.kernel32.CreateMutexW(None, False, NAME)
    if ctypes.windll.kernel32.GetLastError() != 183:
        return False
    u = ctypes.windll.user32
    w = u.FindWindowW(None, NAME)
    if w:
        if u.IsIconic(w):
            u.ShowWindow(w, 9)
        u.SetForegroundWindow(w)
    return True


class Window:
    def __init__(self, window):
        self.window = window

    def full(self):
        self.window.toggle_fullscreen()

    def choose(self, kind):
        return [Path(f) for f in self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=(kind,)) or ()]

    def save(self, name, data):
        got = self.window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name)
        if not got:
            return ""
        file = got if isinstance(got, str) else got[0]
        Path(file).write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return file


def main():
    if already_open():
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    lang, region = windows_language()
    app = server.App(DATA, HERE / "web", lang, region in FAHRENHEIT, region in MILES)
    local = server.start(app)
    place = DATA / "finestra.json"
    size = read_json(place, {})
    if size.get("w", 0) < 400 or size.get("h", 0) < 400:
        size = {"max": size.get("max", False)}
    window = webview.create_window(NAME, local.url, width=size.get("w", 1240), height=size.get("h", 800), min_size=(420, 480),
                                   maximized=size.get("max", False), background_color="#07090C")
    app.window = Window(window)
    state = {"max": size.get("max", False), "w": size.get("w", 1240), "h": size.get("h", 800)}

    def resized(w, h):
        if not state["max"] and w >= 400 and h >= 400:  # ridotta a icona misura 160x28
            state.update(w=int(w), h=int(h))

    window.events.maximized += lambda: state.update(max=True)
    window.events.restored += lambda: state.update(max=False)
    window.events.resized += resized
    window.events.closing += lambda: write_json(place, state)

    def end():
        app.recorder.stop()
        app.obd.stop()
        os._exit(0)

    def closed():
        # Una volta il processo e' rimasto vivo senza finestra, e da li' il programma non si riapriva piu'.
        late = threading.Timer(4, end)
        late.daemon = True
        late.start()

    window.events.closed += closed
    webview.start(private_mode=False, storage_path=str(DATA / "webview"), icon=str(HERE / "opencarscan.ico"))
    end()


if __name__ == "__main__":
    main()

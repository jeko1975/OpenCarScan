# Compila con: windows\build.ps1
from pathlib import Path

HERE = Path(SPECPATH)

a = Analysis(
    [str(HERE / "opencarscan.py")],
    pathex=[str(HERE)],
    datas=[(str(HERE / "web"), "web"), (str(HERE / "opencarscan.ico"), "."), (str(HERE.parent / "LICENSE"), "."),
           (str(HERE.parent / "android/app/src/main/resources/dev/opencarscan/obd/NOTICE-dtc.txt"), ".")],
    hiddenimports=["webview.platforms.edgechromium", "clr"],
    excludes=["tkinter", "unittest", "pydoc", "numpy", "PIL", "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi", "cefpython3",
              "webview.platforms.qt", "webview.platforms.gtk", "webview.platforms.cocoa", "webview.platforms.cef", "webview.platforms.android",
              "setuptools", "pip", "sqlite3", "lib2to3"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="OpenCarScan", console=False, upx=False,
          icon=str(HERE / "opencarscan.ico"), version=str(HERE / "versione.txt"))

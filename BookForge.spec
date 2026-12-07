# PyInstaller spec - one-folder app (fast start, easy self-update)
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [("assets", "assets")], [], []
for pkg in ("reportlab", "pyphen", "pypdfium2", "pypdfium2_raw", "certifi"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PyQt5", "PyQt6", "numpy", "pandas", "scipy",
              "notebook", "test", "idlelib", "turtledemo"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BookForge", console=False, icon="assets/icon.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="BookForge")

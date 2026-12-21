# PyInstaller spec: one folder (onedir), no console window.
# Onedir, not onefile: onefile unpacks itself to a temp folder at every start, which antivirus
# scanners often flag, and Velopack needs a folder anyway.
from PyInstaller.utils.hooks import collect_submodules

hidden = (
    collect_submodules("pystray")
    + collect_submodules("pynput")
    + collect_submodules("keyring.backends")
    + ["win32ctypes.core"]
)

a = Analysis(
    ["entry.py"],
    pathex=["../src"],
    hiddenimports=hidden,
    excludes=["matplotlib", "pandas", "scipy", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GeminiDictation",
    console=False,
    icon="build/icon.ico",
    version="build/version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="GeminiDictation")

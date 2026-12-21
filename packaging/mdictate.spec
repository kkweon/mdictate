# PyInstaller spec: one folder (onedir), no console window.
# Onedir, not onefile: onefile unpacks itself to a temp folder at every start, which antivirus
# scanners often flag, and Velopack needs a folder anyway.
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = (
    collect_submodules("pystray")
    + collect_submodules("pynput")
    + collect_submodules("keyring.backends")
    + ["win32ctypes.core"]
)

# Theme files for the settings window, and the changelog for its "What's new" button
# (written by semantic-release in the release commit this build is made from).
datas = collect_data_files("sv_ttk")
if os.path.isfile("../CHANGELOG.md"):
    datas.append(("../CHANGELOG.md", "."))

a = Analysis(
    ["entry.py"],
    pathex=[".."],
    hiddenimports=hidden,
    datas=datas,
    excludes=["matplotlib", "pandas", "scipy", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="mdictate",
    console=False,
    icon="build/icon.ico",
    version="build/version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="mdictate")

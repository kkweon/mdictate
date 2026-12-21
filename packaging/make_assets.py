"""Write build/icon.ico (the tray's idle icon) and build/version_info.txt (exe properties)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "src"))

from mdictate import __version__  # noqa: E402
from mdictate.tray import _icon_image  # noqa: E402

out = ROOT / "build"
out.mkdir(exist_ok=True)
img = _icon_image("idle").resize((256, 256))
img.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

nums = tuple(int(x) for x in __version__.split(".")) + (0,)
(out / "version_info.txt").write_text(
    f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'kkweon'),
    StringStruct('FileDescription', 'mdictate (micro dictate) - push-to-talk voice typing'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('ProductName', 'mdictate'),
    StringStruct('ProductVersion', '{__version__}'),
    StringStruct('OriginalFilename', 'mdictate.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""",
    encoding="utf-8",
)
print(__version__)

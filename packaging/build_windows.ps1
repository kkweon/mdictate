# Build the Windows installer: PyInstaller (one folder) -> Velopack (Setup.exe + update packages).
# Output: packaging\releases\  (mdictate-win-Setup.exe, *.nupkg, releases.win.json, ...)
#
# Needs: .venv with the app + pyinstaller + velopack; vpk (dotnet tool, same version as the
# velopack Python package) on PATH or in $env:VPK.
#
#   powershell -File packaging\build_windows.ps1
#   releases are built and published by CI (.github/workflows/release.yml), not by hand
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root '.venv\Scripts\python.exe'
$vpk = if ($env:VPK) { $env:VPK } else { 'vpk' }
Set-Location $PSScriptRoot

$version = (& $py make_assets.py).Trim()
Write-Host "version $version"

& $py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller mdictate.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed' }

& $vpk pack --packId mdictate --packVersion $version --packDir dist\mdictate `
    --mainExe mdictate.exe --packTitle 'mdictate' --packAuthors kkweon `
    --icon build\icon.ico --outputDir releases --shortcuts StartMenuRoot
if ($LASTEXITCODE) { throw 'vpk pack failed' }
Get-ChildItem releases | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }

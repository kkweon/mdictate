# Build the Windows installer: PyInstaller (one folder) -> Velopack (Setup.exe + update packages).
# Output: packaging\releases\  (GeminiDictation-win-Setup.exe, *.nupkg, releases.win.json, ...)
#
# Needs: .venv with the app + pyinstaller + velopack; vpk (dotnet tool, same version as the
# velopack Python package) on PATH or in $env:VPK.
#
#   powershell -File packaging\build_windows.ps1
#   then upload:  vpk upload github --repoUrl https://github.com/kkweon/gemini-dictation-releases --token <token> --publish
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $root '.venv\Scripts\python.exe'
$vpk = if ($env:VPK) { $env:VPK } else { 'vpk' }
Set-Location $PSScriptRoot

$version = (& $py make_assets.py).Trim()
Write-Host "version $version"

& $py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller gemini-dictation.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed' }

& $vpk pack --packId GeminiDictation --packVersion $version --packDir dist\GeminiDictation `
    --mainExe GeminiDictation.exe --packTitle 'Gemini Dictation' --packAuthors kkweon `
    --icon build\icon.ico --outputDir releases --shortcuts StartMenuRoot
if ($LASTEXITCODE) { throw 'vpk pack failed' }
Get-ChildItem releases | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }

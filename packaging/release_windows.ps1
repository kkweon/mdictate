# Publish a new version for the family: build, then upload to the public releases repo.
# Installed copies find it within 6 hours (or at next start), download it in the background,
# and switch to it at the next start or from the tray menu.
#
#   1. Raise __version__ in src/gemini_dictation/__init__.py and commit.
#   2. powershell -File packaging\release_windows.ps1
#
# Source stays in the private repo; only the built packages go to RELEASES_REPO.
# Uses the GitHub CLI login (gh auth login) for the upload token.
$ErrorActionPreference = 'Stop'
$releasesRepo = 'https://github.com/kkweon/gemini-dictation-releases'
$here = $PSScriptRoot
$vpk = if ($env:VPK) { $env:VPK } else { 'vpk' }

# Start from what is already published, so Velopack can make a small delta package.
New-Item -ItemType Directory -Force "$here\releases" | Out-Null
$token = (gh auth token).Trim()
& $vpk download github --repoUrl $releasesRepo --token $token --outputDir "$here\releases"

& "$here\build_windows.ps1"
if ($LASTEXITCODE) { throw 'build failed' }

& $vpk upload github --repoUrl $releasesRepo --token $token --outputDir "$here\releases" --publish --merge
if ($LASTEXITCODE) { throw 'upload failed' }
Write-Host "published to $releasesRepo/releases"

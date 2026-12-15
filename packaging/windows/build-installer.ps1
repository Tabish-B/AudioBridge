param(
    [string]$FfmpegDirectory = $env:AUDIOBRIDGE_FFMPEG_DIR,
    [string]$InnoCompiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = Join-Path $repoRoot ".venv-win\Scripts\python.exe"
$distDirectory = Join-Path $repoRoot "dist\AudioBridge"
$installerDirectory = Join-Path $repoRoot "dist\installer"
$icon = Join-Path $repoRoot "assets\icons\AudioBridge.ico"
$versionSource = Get-Content (Join-Path $repoRoot "version.py") -Raw

if ($versionSource -notmatch '__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"') {
    throw "Could not read a release version from version.py."
}
$version = $Matches[1]

if (-not $FfmpegDirectory) {
    throw "Set AUDIOBRIDGE_FFMPEG_DIR to the folder containing redistributable ffmpeg.exe and ffprobe.exe files."
}
foreach ($name in @("ffmpeg.exe", "ffprobe.exe")) {
    if (-not (Test-Path (Join-Path $FfmpegDirectory $name) -PathType Leaf)) {
        throw "Missing $name in $FfmpegDirectory."
    }
}
if (-not (Test-Path $InnoCompiler -PathType Leaf)) {
    throw "Inno Setup 6 compiler not found at '$InnoCompiler'. Install Inno Setup 6 or pass -InnoCompiler."
}

if (-not (Test-Path $python -PathType Leaf)) {
    & py -3.12 -m venv (Join-Path $repoRoot ".venv-win")
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Python 3.12 build environment." }
}
& $python -m pip install -r (Join-Path $repoRoot "requirements.txt") -r (Join-Path $repoRoot "requirements-windows-build.txt")
if ($LASTEXITCODE -ne 0) { throw "Could not install the Windows packaging requirements." }

Remove-Item (Join-Path $repoRoot "build\AudioBridge") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $distDirectory -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $installerDirectory -Recurse -Force -ErrorAction SilentlyContinue
New-Item $installerDirectory -ItemType Directory -Force | Out-Null

$pyinstallerArgs = @(
    "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
    "--name", "AudioBridge", "--icon", $icon,
    "--distpath", (Join-Path $repoRoot "dist"),
    "--workpath", (Join-Path $repoRoot "build"),
    "--add-data", "$(Join-Path $repoRoot 'assets');assets",
    "--add-data", "$(Join-Path $repoRoot 'ui\theme.qss');ui",
    "--add-binary", "$(Join-Path $FfmpegDirectory 'ffmpeg.exe');.",
    "--add-binary", "$(Join-Path $FfmpegDirectory 'ffprobe.exe');.",
    (Join-Path $repoRoot "audio_converter.py")
)
Get-ChildItem -Path $FfmpegDirectory -Filter "*.dll" -File | ForEach-Object {
    $pyinstallerArgs += @("--add-binary", "$($_.FullName);.")
}
& $python @pyinstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed to package AudioBridge." }

& $python (Join-Path $PSScriptRoot "collect-notices.py") $distDirectory (Join-Path $FfmpegDirectory "ffmpeg.exe")
if ($LASTEXITCODE -ne 0) { throw "Could not collect third-party license notices." }

$env:AUDIOBRIDGE_VERSION = $version
$env:AUDIOBRIDGE_REPO_DIR = $repoRoot
$env:AUDIOBRIDGE_DIST_DIR = $distDirectory
$env:AUDIOBRIDGE_INSTALLER_DIR = $installerDirectory
& $InnoCompiler (Join-Path $PSScriptRoot "AudioBridge.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed to build the installer." }

Write-Host "Installer created: $(Join-Path $installerDirectory "AudioBridge-Setup-$version.exe")"

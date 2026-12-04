# Builds the Windows release: vcam DLL (MSBuild) + standalone exes (PyInstaller) -> release\PS3Eye-windows.zip
# Needs: VS 2022 Build Tools (C++), Python 3 with: pyusb libusb-package numpy opencv-python-headless sounddevice pyinstaller
# native tools log to stderr (fatal under 'Stop' in PS 5.1): check exit codes instead
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot

$msbuild = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * `
    -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' | Select-Object -First 1
# upstream post-build step (copy to dist\) breaks on paths with spaces and isn't needed: skip it
& $msbuild vcam\softcam.sln /t:softcam /p:Configuration=Release /p:Platform=x64 /p:PostBuildEventUseInBuild=false /m /v:minimal /nologo
if (-not (Test-Path vcam\x64\Release\softcam.dll)) { throw 'build softcam.dll fallita' }

# onedir, not onefile: onefile unpacks ~70 MB to %TEMP% on every start (left behind when killed)
# and trips antivirus heuristics more often
$common = '--noconfirm', '--onedir', '--noconsole', '--distpath', 'build\dist', '--workpath', 'build\work', '--specpath', 'build'
python -m PyInstaller @common --log-level WARN --name ps3eye_service --collect-all libusb_package ps3eye_service.py
if ($LASTEXITCODE) { throw 'PyInstaller ps3eye_service fallito' }
python -m PyInstaller @common --log-level WARN --name companion --exclude-module cv2 --collect-all sounddevice companion.py
if ($LASTEXITCODE) { throw 'PyInstaller companion fallito' }

$out = 'release\PS3Eye'
Remove-Item release -Recurse -Force -ErrorAction SilentlyContinue
New-Item $out -ItemType Directory | Out-Null
Copy-Item build\dist\ps3eye_service "$out\service" -Recurse
Copy-Item build\dist\companion "$out\companion" -Recurse
Copy-Item vcam\x64\Release\softcam.dll "$out\service"
Copy-Item install.ps1, README.md, LICENSE $out
Copy-Item vcam\LICENSE "$out\softcam-LICENSE.txt"
Compress-Archive "$out\*" release\PS3Eye-windows.zip
Get-ChildItem $out | Select-Object Name, Length
"zip: {0:N1} MB" -f ((Get-Item release\PS3Eye-windows.zip).Length / 1MB)

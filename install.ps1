# Per-user install (no admin): registers the "PS3 Eye Camera" DirectShow device in HKCU
# and starts the feeder at logon. Prerequisite once per PC: WinUSB on MI_00 (see README).
# Works from the release zip (ps3eye_service.exe + softcam.dll) or from sources (Python).
# Uninstall: .\install.ps1 -Uninstall
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$clsid   = '{4408A2CE-1E35-4F89-A5BA-33CA90C19212}'
$videoIn = '{860BB310-5D01-11d0-BD3B-00A0C911CE86}'  # CLSID_VideoInputDeviceCategory
$classes = 'HKCU:\Software\Classes\CLSID'
$runKey  = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$dll     = @((Join-Path $PSScriptRoot 'softcam.dll'), (Join-Path $PSScriptRoot 'vcam\x64\Release\softcam.dll')) |
           Where-Object { Test-Path $_ } | Select-Object -First 1
$exe     = Join-Path $PSScriptRoot 'ps3eye_service.exe'
$script  = Join-Path $PSScriptRoot 'ps3eye_service.py'
$startLnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'PS3 Eye.lnk'

# stop any running feeder (exe or Python, from any install location)
Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq 'ps3eye_service.exe' -or $_.CommandLine -like '*ps3eye_service.py*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

if ($Uninstall) {
    Remove-Item "$classes\$clsid", "$classes\$videoIn\Instance\$clsid" -Recurse -ErrorAction SilentlyContinue
    Remove-ItemProperty $runKey -Name 'PS3EyeCamera' -ErrorAction SilentlyContinue
    Start-Sleep 1  # let the killed feeder release its files
    Remove-Item $startLnk -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $env:LOCALAPPDATA 'PS3Eye\app') -Recurse -Force -ErrorAction SilentlyContinue
    'PS3 Eye Camera rimossa (impostazioni e log restano in %LOCALAPPDATA%\PS3Eye).'
    return
}

if (-not $dll) { throw "Manca softcam.dll: usa lo zip di release o esegui build.ps1." }
if (Test-Path $exe) {
    # release: install a private copy, so deleting the downloaded folder doesn't break the camera
    $app = Join-Path $env:LOCALAPPDATA 'PS3Eye\app'
    New-Item $app -ItemType Directory -Force | Out-Null
    Get-ChildItem $PSScriptRoot -File | Where-Object { $_.FullName -ne (Join-Path $app $_.Name) } |
        Copy-Item -Destination $app -Force
    $dll, $file, $argv = (Join-Path $app 'softcam.dll'), (Join-Path $app 'ps3eye_service.exe'), @()
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($startLnk)
    $lnk.TargetPath = Join-Path $app 'companion.exe'
    $lnk.Description = 'PS3 Eye: impostazioni, anteprima, microfono'
    $lnk.Save()
} else {
    $file, $argv = (Get-Command pythonw.exe).Source, @("`"$script`"")
}

New-Item "$classes\$clsid\InprocServer32" -Force | Out-Null
Set-Item "$classes\$clsid" 'PS3 Eye Camera'
Set-Item "$classes\$clsid\InprocServer32" $dll
Set-ItemProperty "$classes\$clsid\InprocServer32" ThreadingModel 'Both'

$inst = "$classes\$videoIn\Instance\$clsid"
New-Item $inst -Force | Out-Null
Set-ItemProperty $inst FriendlyName 'PS3 Eye Camera'
Set-ItemProperty $inst CLSID $clsid

Set-ItemProperty $runKey 'PS3EyeCamera' ((@("`"$file`"") + $argv) -join ' ')
if ($argv) { Start-Process $file -ArgumentList $argv -WorkingDirectory $PSScriptRoot }
else { Start-Process $file -WorkingDirectory $PSScriptRoot }
"Installata: 'PS3 Eye Camera'. Impostazioni: companion. Log: $env:LOCALAPPDATA\PS3Eye\service.log"

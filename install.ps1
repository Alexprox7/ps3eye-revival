# Per-user install (no admin): registers the "PS3 Eye Camera" DirectShow device in HKCU
# and keeps the feeder running via a per-user scheduled task. Prerequisite once per PC:
# WinUSB on MI_00 (see README). Works from the release zip or from sources (Python).
# Uninstall: .\install.ps1 -Uninstall
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'

$clsid    = '{4408A2CE-1E35-4F89-A5BA-33CA90C19212}'
$videoIn  = '{860BB310-5D01-11d0-BD3B-00A0C911CE86}'  # CLSID_VideoInputDeviceCategory
$classes  = 'HKCU:\Software\Classes\CLSID'
$runKey   = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$taskName = 'PS3Eye Camera'
$app      = Join-Path $env:LOCALAPPDATA 'PS3Eye\app'
$startLnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'PS3 Eye.lnk'
$me       = "$env:USERDOMAIN\$env:USERNAME"

# stop any running feeder (exe or Python, any install location) and remove old autostart entries
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
Remove-ItemProperty $runKey -Name 'PS3EyeCamera' -ErrorAction SilentlyContinue  # v1.0.0 used the Run key
Get-CimInstance Win32_Process |
    Where-Object { $_.Name -eq 'ps3eye_service.exe' -or $_.CommandLine -like '*ps3eye_service.py*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 1  # let the killed feeder release its files

if ($Uninstall) {
    Remove-Item "$classes\$clsid", "$classes\$videoIn\Instance\$clsid" -Recurse -ErrorAction SilentlyContinue
    Remove-Item $startLnk -ErrorAction SilentlyContinue
    Remove-Item $app -Recurse -Force -ErrorAction SilentlyContinue
    'PS3 Eye Camera rimossa (impostazioni e log restano in %LOCALAPPDATA%\PS3Eye).'
    return
}

if (Test-Path (Join-Path $PSScriptRoot 'service\ps3eye_service.exe')) {
    # release: install a private copy, so deleting the downloaded folder doesn't break the camera
    if ($PSScriptRoot -ne $app) {
        Remove-Item $app -Recurse -Force -ErrorAction SilentlyContinue
        New-Item $app -ItemType Directory -Force | Out-Null
        Copy-Item (Join-Path $PSScriptRoot '*') $app -Recurse -Force
    }
    # Shells started by an MSIX-packaged app (some IDE/AI-assistant terminals) silently redirect AppData
    # writes into that app's private container: it all looks installed, but Windows never sees the files.
    $probe = Join-Path $app ".probe-$PID"
    Set-Content $probe ''
    $virtual = Get-ChildItem "$env:LOCALAPPDATA\Packages\*\LocalCache\Local\PS3Eye\app\.probe-$PID" -Force -ErrorAction SilentlyContinue
    Remove-Item $probe
    if ($virtual) {
        throw "Questa finestra e' dentro il contenitore di un'app ($($virtual.FullName.Split('\')[6])): i file non sarebbero visibili a Windows. Esegui install.ps1 da una normale finestra PowerShell (Start > PowerShell)."
    }
    $dll  = Join-Path $app 'service\softcam.dll'
    $file = Join-Path $app 'service\ps3eye_service.exe'
    $argv = ''
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($startLnk)
    $lnk.TargetPath = Join-Path $app 'companion\companion.exe'
    $lnk.Description = 'PS3 Eye: impostazioni, anteprima, microfono'
    $lnk.Save()
} else {
    $dll  = Join-Path $PSScriptRoot 'vcam\x64\Release\softcam.dll'
    if (-not (Test-Path $dll)) { throw "Manca softcam.dll: usa lo zip di release o esegui build.ps1." }
    $file = (Get-Command pythonw.exe).Source
    $argv = "`"$(Join-Path $PSScriptRoot 'ps3eye_service.py')`""
}

New-Item "$classes\$clsid\InprocServer32" -Force | Out-Null
Set-Item "$classes\$clsid" 'PS3 Eye Camera'
Set-Item "$classes\$clsid\InprocServer32" $dll
Set-ItemProperty "$classes\$clsid\InprocServer32" ThreadingModel 'Both'
$inst = "$classes\$videoIn\Instance\$clsid"
New-Item $inst -Force | Out-Null
Set-ItemProperty $inst FriendlyName 'PS3 Eye Camera'
Set-ItemProperty $inst CLSID $clsid

# Autostart: a scheduled task, not the Run key (Explorer was seen silently skipping our Run entry).
# Triggers: logon + unlock, then every 5 min as a watchdog; a second copy exits at once (mutex).
$action = if ($argv) { New-ScheduledTaskAction -Execute $file -Argument $argv -WorkingDirectory (Split-Path $file) }
          else { New-ScheduledTaskAction -Execute $file -WorkingDirectory (Split-Path $file) }
$logon = New-ScheduledTaskTrigger -AtLogOn -User $me
$logon.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
$unlockClass = Get-CimClass MSFT_TaskSessionStateChangeTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
$unlock = New-CimInstance -CimClass $unlockClass -ClientOnly -Property @{ StateChange = 8; UserId = $me }  # 8 = SessionUnlock
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan) -MultipleInstances IgnoreNew -Hidden
$principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
try {
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $logon, $unlock -Settings $settings `
        -Principal $principal -Description 'PS3 Eye Revival: alimenta la webcam "PS3 Eye Camera"' | Out-Null
    Start-ScheduledTask -TaskName $taskName
    $how = "operazione pianificata '$taskName'"
} catch {
    # e.g. Task Scheduler restricted by policy: fall back to the Run key
    Set-ItemProperty $runKey 'PS3EyeCamera' ("`"$file`" $argv").Trim()
    if ($argv) { Start-Process $file -ArgumentList $argv } else { Start-Process $file }
    $how = "chiave Run (operazione pianificata non consentita: $($_.Exception.Message))"
}
"Installata: 'PS3 Eye Camera'. Avvio automatico: $how. Log: $env:LOCALAPPDATA\PS3Eye\service.log"

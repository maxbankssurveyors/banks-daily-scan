# Creates the Windows scheduled task "Banks job cards": every day at 06:00, runs run_daily.bat as the signed-in user.
# Wakes the PC from sleep, runs as soon as possible if 06:00 was missed (PC off), stops after 4 hours, never two at once.
# Run once in PowerShell:  powershell -ExecutionPolicy Bypass -File .\register_daily_task.ps1
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$action   = New-ScheduledTaskAction -Execute (Join-Path $dir "run_daily.bat") -WorkingDirectory $dir
$trigger  = New-ScheduledTaskTrigger -Daily -At 06:00
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Banks job cards" -Description "Banks Client Register and job cards: daily 06:00 run (emailsync\run_daily.bat)" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Get-ScheduledTask -TaskName "Banks job cards" | Select-Object TaskName, State

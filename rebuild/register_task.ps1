# Creates the nightly task (runs as Nathan, only while he is signed in to Windows, so Claude/Codex logins work).
# Usage: powershell -File register_task.ps1 [-Enable]
param([switch]$Enable)
$ps1 = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "nightly.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ps1`""
$trigger = New-ScheduledTaskTrigger -Daily -At 1:00AM
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 5) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "ttt-rebuild-nightly" -Action $action -Trigger $trigger -Settings $settings `
  -Description "Texas Trial Tracker rebuild: pick, build 1 long-form + 1 Short into D:\Boyd Clips\rebuild-tray and the OneDrive desktop folder. Never uploads." -Force | Out-Null
if (-not $Enable) { Disable-ScheduledTask -TaskName "ttt-rebuild-nightly" | Out-Null }
Get-ScheduledTask -TaskName "ttt-rebuild-nightly" | Select-Object TaskName, State

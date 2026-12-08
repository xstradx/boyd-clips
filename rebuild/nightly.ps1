# Windows task "ttt-rebuild-nightly" (1:00 AM). Builds one long-form + one Short into the tray. NEVER uploads.
$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONIOENCODING = "utf-8"
$log = "D:\Boyd Clips\rebuild-tray\nightly_console.log"
New-Item -ItemType Directory -Force "D:\Boyd Clips\rebuild-tray" | Out-Null
"=== $(Get-Date -Format s) start" | Out-File -Append -Encoding utf8 $log
$code = 1
try {
    & python "$here\nightly.py" *>> $log
    $code = $LASTEXITCODE
} catch {
    "launch failed: $_" | Out-File -Append -Encoding utf8 $log
    $code = 1
}
"=== $(Get-Date -Format s) exit $code" | Out-File -Append -Encoding utf8 $log
exit $code

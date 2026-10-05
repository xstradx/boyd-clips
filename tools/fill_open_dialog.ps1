<#
.SYNOPSIS
  Fill a Chrome-owned Windows "Open" file dialog with a path and confirm it.

.DESCRIPTION
  Generic companion to studio_upload.ps1 for sites other than YouTube Studio
  (e.g. Meta Business Suite). The caller clicks the site's upload button with the
  browser tools first; this script then waits for the native picker, which must be
  a #32770 dialog titled "Open" owned by a chrome.exe process. It sets the file-name
  box with WM_SETTEXT (sent to the dialog's own edit control, so it cannot land in
  another app), reads it back, and clicks the dialog's Open button (control id 1).
  Anything else in the foreground: it stops without typing.
#>
param(
  [Parameter(Mandatory)][string]$File,
  [int]$TimeoutMs = 15000
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $File)) { throw "No such file: $File" }

Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class W {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EnumProc p, IntPtr l);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr h, int id);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, string l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, StringBuilder l);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
}
"@

function Get-Cls($h) { $s = New-Object Text.StringBuilder 256; [void][W]::GetClassName($h, $s, 256); $s.ToString() }
function Get-Txt($h) { $s = New-Object Text.StringBuilder 512; [void][W]::GetWindowText($h, $s, 512); $s.ToString() }

$deadline = (Get-Date).AddMilliseconds($TimeoutMs)
$dlg = [IntPtr]::Zero
while ((Get-Date) -lt $deadline -and $dlg -eq [IntPtr]::Zero) {
  $found = New-Object System.Collections.Generic.List[IntPtr]
  [void][W]::EnumWindows({ param($h, $l)
      if ([W]::IsWindowVisible($h) -and (Get-Cls $h) -eq '#32770' -and (Get-Txt $h) -eq 'Open') {
        $procId = 0; [void][W]::GetWindowThreadProcessId($h, [ref]$procId)
        if ((Get-Process -Id $procId -ErrorAction SilentlyContinue).ProcessName -eq 'chrome') { $found.Add($h) }
      }
      $true }, [IntPtr]::Zero)
  if ($found.Count -eq 1) { $dlg = $found[0] } elseif ($found.Count -gt 1) { throw "More than one Chrome Open dialog; stopping." }
  else { Start-Sleep -Milliseconds 200 }
}
if ($dlg -eq [IntPtr]::Zero) { throw "No Chrome 'Open' dialog appeared within $TimeoutMs ms." }

# File-name box: the Edit inside the ComboBoxEx32 (id 0x47C), else the first Edit.
$edit = [IntPtr]::Zero
$cbx = [W]::GetDlgItem($dlg, 0x47C)
if ($cbx -ne [IntPtr]::Zero) {
  [void][W]::EnumChildWindows($cbx, { param($h, $l) if ((Get-Cls $h) -eq 'Edit' -and $script:edit -eq [IntPtr]::Zero) { $script:edit = $h }; $true }, [IntPtr]::Zero)
}
if ($edit -eq [IntPtr]::Zero) {
  [void][W]::EnumChildWindows($dlg, { param($h, $l) if ((Get-Cls $h) -eq 'Edit' -and $script:edit -eq [IntPtr]::Zero) { $script:edit = $h }; $true }, [IntPtr]::Zero)
}
if ($edit -eq [IntPtr]::Zero) { throw "Open dialog has no file-name box; stopping." }

$WM_SETTEXT = 0x000C; $WM_GETTEXT = 0x000D; $BM_CLICK = 0x00F5
[void][W]::SendMessage($edit, $WM_SETTEXT, [IntPtr]::Zero, $File)
$sb = New-Object Text.StringBuilder 1024
[void][W]::SendMessage($edit, $WM_GETTEXT, [IntPtr]1024, $sb)
if ($sb.ToString() -ne $File) { throw "Read-back mismatch: '$($sb.ToString())'" }

$ok = [W]::GetDlgItem($dlg, 1)
if ($ok -eq [IntPtr]::Zero) { throw "No Open button; stopping." }
[void][W]::SendMessage($ok, $BM_CLICK, [IntPtr]::Zero, [IntPtr]::Zero)

$closeBy = (Get-Date).AddSeconds(5)
while ((Get-Date) -lt $closeBy -and [W]::IsWindow($dlg)) { Start-Sleep -Milliseconds 100 }
if ([W]::IsWindow($dlg)) { throw "Dialog still open after confirming." }
"OK: handed $File to the picker"

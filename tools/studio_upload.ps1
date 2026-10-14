<#
.SYNOPSIS
  Hand one video file to YouTube Studio's native "Open" dialog, safely.

.DESCRIPTION
  Does the one step of a Studio upload that the browser tools cannot do (the
  Claude-in-Chrome file_upload bridge caps at 10 MB): click "Select files" in
  Studio's upload dialog and give the resulting Windows file picker a path.
  Everything else in the form is done by DOM with the browser tools - see the
  youtube-channel skill, section 1.

  Built 2026-09-29 after one Short took ~40 minutes to schedule because the old
  procedure (ui2.ps1) clicked stored pixel coordinates, focused windows with
  ShowWindow(SW_RESTORE) (which un-maximises / un-snaps a window, so it moved
  between calls), and pasted as soon as the foreground stopped being Studio -
  which once put the path into the Claude app.

  What this script does, in order:
    1. Finds visible Chrome windows (class Chrome_WidgetWin_1, process chrome)
       whose title contains "YouTube Studio" (and -Marker, if given), by handle.
       With several, it picks the one whose captured content shows "Select
       files"; if that is not exactly one window it stops.
    2. Brings that window forward without SW_RESTORE on a non-minimised window,
       then waits until its rect has stopped changing.
    3. Captures the window as it is on screen NOW and template-matches the
       "Select files" button (tools/studio_locate.py). No stored coordinates.
    4. Immediately before clicking, re-reads the rect (must equal the rect of
       the capture), confirms the window is foreground, and confirms the window
       under the click point belongs to it. Otherwise it re-measures (3 tries).
    5. Waits for the foreground window to be exactly title "Open", class
       #32770, process chrome, owned by the Studio window, containing a
       file-name box. Anything else: stop, nothing typed.
    6. -WhatIf / -DryRun: prints what it would do, closes the picker with
       WM_CLOSE (= Cancel, no keystroke), and stops. The path is never set.
       Live: re-checks the foreground, sets the file-name box with WM_SETTEXT
       (sent to that dialog's own edit control - it cannot land in another
       app), reads it back, re-checks the foreground again, then presses Enter
       (or clicks the dialog's Open button if focus is not in the file-name
       box), and confirms the picker closed.

  Live mode is an UPLOAD. It needs Nathan's OK in the same turn.

.PARAMETER File        Absolute path of the video to hand to the picker.
.PARAMETER DryRun      Alias -WhatIf. Everything up to, not including, the paste.
.PARAMETER Marker      Extra text the window title must contain. Set it from the
                       automation tab first (document.title = 'UPL-xxxx ' + document.title)
                       so the script can only act on the window that holds that tab.
.PARAMETER Hwnd        Act only on this window handle (from -List).
.PARAMETER List        List candidate windows and exit.
.PARAMETER CaptureOnly Focus + stabilise + capture the window, print the PNG and rect, exit.
.PARAMETER ClickX/ClickY/ExpectFrame
                       Fallback when the template no longer matches: screen
                       coordinates measured by the caller from a -CaptureOnly
                       capture taken this turn. ExpectFrame is that capture's
                       "L,T,R,B"; the click is refused if the window has moved.
.PARAMETER SelfTest    Local test of the dialog guard and the paste against a
                       WinForms Open dialog in a child process. Never touches Chrome.

.EXAMPLE
  pwsh -NoProfile -File tools\studio_upload.ps1 -File "D:\Boyd Clips\...\short.mp4" -Marker UPL-7f3a -WhatIf
#>
[CmdletBinding()]
param(
  [string]$File,
  [Alias('WhatIf')][switch]$DryRun,
  [string]$Marker,
  [long]$Hwnd = 0,
  [switch]$List,
  [switch]$CaptureOnly,
  [int]$ClickX = -1,
  [int]$ClickY = -1,
  [string]$ExpectFrame,
  [switch]$SelfTest,
  [double]$MinScore = 0.90,
  [int]$DialogTimeoutMs = 10000,
  [string]$Template,
  [string]$OutDir = (Join-Path $env:TEMP 'studio_upload')
)

$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 leaves $PSScriptRoot empty inside param() defaults.
$here = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $Template) { $Template = Join-Path $here 'studio_templates' }
$src = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public static class StudioUp1 {
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom;
    public override string ToString() { return Left + "," + Top + "," + Right + "," + Bottom; } }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
  [StructLayout(LayoutKind.Sequential)] public struct GUITHREADINFO {
    public int cbSize; public int flags; public IntPtr hwndActive, hwndFocus, hwndCapture,
    hwndMenuOwner, hwndMoveSize, hwndCaret; public RECT rcCaret; }

  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
  [DllImport("shcore.dll")] public static extern int SetProcessDpiAwareness(int v);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr p);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int a, out RECT r, int sz);
  [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int a, out int v, int sz);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool attach);
  [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, uint cmd);
  [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
  [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
  [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr h);
  [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint tid, ref GUITHREADINFO gi);
  [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT p);
  [DllImport("user32.dll")] static extern void mouse_event(uint f, int dx, int dy, uint d, IntPtr e);
  [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, IntPtr extra);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, string l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, StringBuilder l);
  [DllImport("user32.dll")] static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);

  public static string Hex(IntPtr h) { return "0x" + h.ToInt64().ToString("X"); }
  public static string Title(IntPtr h) { var s = new StringBuilder(1024); GetWindowTextW(h, s, 1024); return s.ToString(); }
  public static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassNameW(h, s, 256); return s.ToString(); }
  public static uint Pid(IntPtr h) { uint p; GetWindowThreadProcessId(h, out p); return p; }
  public static string ProcName(IntPtr h) {
    try { return Process.GetProcessById((int)Pid(h)).ProcessName; } catch { return ""; } }
  public static bool Cloaked(IntPtr h) { int v; return DwmGetWindowAttribute(h, 14, out v, 4) == 0 && v != 0; }
  public static RECT Frame(IntPtr h) {
    RECT r; if (DwmGetWindowAttribute(h, 9, out r, 16) != 0) GetWindowRect(h, out r); return r; }
  public static RECT WinRect(IntPtr h) { RECT r; GetWindowRect(h, out r); return r; }
  public static bool Same(RECT a, RECT b) {
    return a.Left == b.Left && a.Top == b.Top && a.Right == b.Right && a.Bottom == b.Bottom; }
  public static IntPtr Owner(IntPtr h) { return GetWindow(h, 4); }

  public static List<IntPtr> TopWindows() {
    var list = new List<IntPtr>();
    EnumWindows(delegate(IntPtr h, IntPtr p) { if (IsWindowVisible(h)) list.Add(h); return true; }, IntPtr.Zero);
    return list;
  }
  public static List<IntPtr> Descendants(IntPtr parent) {
    var list = new List<IntPtr>();
    EnumChildWindows(parent, delegate(IntPtr h, IntPtr p) { list.Add(h); return true; }, IntPtr.Zero);
    return list;
  }

  // The file-name box of a Windows file dialog: Edit inside ComboBoxEx32 id 1148
  // (cmb13) on the Vista-style dialog, or an Edit with id 1148 on the old one.
  public static IntPtr FileNameEdit(IntPtr dlg) {
    foreach (var d in Descendants(dlg))
      if (Cls(d) == "ComboBoxEx32" && GetDlgCtrlID(d) == 1148)
        foreach (var e in Descendants(d)) if (Cls(e) == "Edit") return e;
    foreach (var d in Descendants(dlg))
      if (Cls(d) == "Edit" && GetDlgCtrlID(d) == 1148) return d;
    return IntPtr.Zero;
  }
  public static IntPtr OpenButton(IntPtr dlg) {
    foreach (var d in Descendants(dlg)) if (Cls(d) == "Button" && GetDlgCtrlID(d) == 1) return d;
    return IntPtr.Zero;
  }
  public static IntPtr FocusOf(IntPtr h) {
    var gi = new GUITHREADINFO(); gi.cbSize = Marshal.SizeOf(gi);
    uint p; uint tid = GetWindowThreadProcessId(h, out p);
    return GetGUIThreadInfo(tid, ref gi) ? gi.hwndFocus : IntPtr.Zero;
  }
  public static string GetText(IntPtr h) {
    int n = (int)SendMessageW(h, 0x000E, IntPtr.Zero, IntPtr.Zero);
    var s = new StringBuilder(n + 2); SendMessageW(h, 0x000D, (IntPtr)(n + 1), s); return s.ToString();
  }
  public static void SetText(IntPtr h, string v) { SendMessageW(h, 0x000C, IntPtr.Zero, v); }
  public static void CloseWindow(IntPtr h) { PostMessageW(h, 0x0010, IntPtr.Zero, IntPtr.Zero); }
  public static void ClickButton(IntPtr b) { SendMessageW(b, 0x00F5, IntPtr.Zero, IntPtr.Zero); }
  public static void PressEnter() {
    keybd_event(0x0D, 0x1C, 0, IntPtr.Zero); Thread.Sleep(40); keybd_event(0x0D, 0x1C, 2, IntPtr.Zero); }

  // Foreground without SW_RESTORE on a window that is not minimised: SW_RESTORE
  // un-maximises / un-snaps, which is what moved the window between calls.
  public static bool Foreground(IntPtr h) {
    if (IsIconic(h)) ShowWindow(h, 9);
    if (GetForegroundWindow() == h) return true;
    SetForegroundWindow(h); Thread.Sleep(120);
    if (GetForegroundWindow() == h) return true;
    IntPtr fg = GetForegroundWindow(); uint dummy;
    uint fgT = GetWindowThreadProcessId(fg, out dummy), me = GetCurrentThreadId();
    bool att = fgT != me && AttachThreadInput(me, fgT, true);
    BringWindowToTop(h); SetForegroundWindow(h);
    if (att) AttachThreadInput(me, fgT, false);
    Thread.Sleep(150);
    return GetForegroundWindow() == h;
  }

  // "" when the foreground window is the file dialog we are allowed to type
  // into; otherwise the reason it is not. Title and class are checked first.
  public static string Guard(IntPtr expectDlg, string procName, IntPtr expectOwner) {
    IntPtr fg = GetForegroundWindow();
    if (fg == IntPtr.Zero) return "no foreground window";
    string t = Title(fg), c = Cls(fg);
    if (!string.Equals(t, "Open", StringComparison.Ordinal)) return "foreground title is '" + t + "', not exactly 'Open'";
    if (!string.Equals(c, "#32770", StringComparison.Ordinal)) return "foreground class is '" + c + "', not #32770";
    if (expectDlg != IntPtr.Zero && fg != expectDlg) return "foreground is a different 'Open' window (" + Hex(fg) + ", expected " + Hex(expectDlg) + ")";
    if (!string.IsNullOrEmpty(procName) && !string.Equals(ProcName(fg), procName, StringComparison.OrdinalIgnoreCase))
      return "dialog belongs to process '" + ProcName(fg) + "', expected '" + procName + "'";
    if (expectOwner != IntPtr.Zero && Owner(fg) != expectOwner) return "dialog owner is " + Hex(Owner(fg)) + ", expected " + Hex(expectOwner);
    if (FileNameEdit(fg) == IntPtr.Zero) return "no file-name box in the dialog (not a file picker)";
    return "";
  }

  // Click only if the window is still foreground, still at the captured rect,
  // and actually the window under the point. Returns "" on click.
  public static string ClickChecked(IntPtr target, int x, int y, RECT expect) {
    for (int pass = 0; pass < 2; pass++) {
      IntPtr fg = GetForegroundWindow();
      if (fg != target) return "target is not foreground (foreground: '" + Title(fg) + "' " + Cls(fg) + ")";
      RECT f = Frame(target);
      if (!Same(f, expect)) return "window moved/resized since capture: " + expect + " -> " + f;
      if (x < f.Left || x >= f.Right || y < f.Top || y >= f.Bottom) return "point outside the window";
      POINT p; p.X = x; p.Y = y;
      IntPtr root = GetAncestor(WindowFromPoint(p), 2);
      if (root != target) return "point is covered by '" + Title(root) + "' (" + Cls(root) + ", " + ProcName(root) + ")";
      if (pass == 0) { SetCursorPos(x, y); Thread.Sleep(150); }
    }
    // mouse_event clicks wherever the cursor is now. If someone moved the
    // mouse after SetCursorPos, the click would land elsewhere (seen
    // 2026-10-13: the page got the click ~500 px away while the PC was in use).
    POINT c;
    if (!GetCursorPos(out c) || c.X != x || c.Y != y)
      return "cursor moved to (" + c.X + "," + c.Y + ") after positioning at (" + x + "," + y + ") - someone is using the mouse";
    mouse_event(0x0002, 0, 0, 0, IntPtr.Zero); Thread.Sleep(70); mouse_event(0x0004, 0, 0, 0, IntPtr.Zero);
    return "";
  }
}
'@
if (-not ('StudioUp1' -as [type])) { Add-Type -TypeDefinition $src }
try { [StudioUp1]::SetProcessDpiAwarenessContext([IntPtr]-4) | Out-Null } catch { try { [StudioUp1]::SetProcessDpiAwareness(2) | Out-Null } catch {} }
Add-Type -AssemblyName System.Drawing

New-Item -ItemType Directory -Force $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$log = Join-Path $OutDir "run-$stamp.log"
# Write-Host, not Write-Output: functions below return values, and log lines must not leak into them.
function Say([string]$m) { $line = "$(Get-Date -Format 'HH:mm:ss.fff') $m"; Write-Host $line; Add-Content -Path $log -Value $line }
function Done([int]$code, [string]$result) { Say "RESULT: $result"; Say "log: $log"; exit $code }
function HexOf([IntPtr]$h) { [StudioUp1]::Hex($h) }
function Desc([IntPtr]$h) { "$(HexOf $h) '$([StudioUp1]::Title($h))' class=$([StudioUp1]::Cls($h)) proc=$([StudioUp1]::ProcName($h))" }

# Capture a window's visible frame. -Print uses PrintWindow (works while covered,
# used only to choose between several Studio windows); default is the screen.
function Capture([IntPtr]$h, [string]$path, [switch]$Print) {
  $f = [StudioUp1]::Frame($h)
  $w = $f.Right - $f.Left; $hh = $f.Bottom - $f.Top
  if ($w -le 0 -or $hh -le 0) { return $null }
  $bmp = New-Object System.Drawing.Bitmap $w, $hh
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  if ($Print) {
    $wr = [StudioUp1]::WinRect($h)
    $full = New-Object System.Drawing.Bitmap ($wr.Right - $wr.Left), ($wr.Bottom - $wr.Top)
    $gf = [System.Drawing.Graphics]::FromImage($full); $hdc = $gf.GetHdc()
    $ok = [StudioUp1]::PrintWindow($h, $hdc, 2)
    $gf.ReleaseHdc($hdc); $gf.Dispose()
    $g.DrawImage($full, (New-Object System.Drawing.Rectangle 0, 0, $w, $hh), ($f.Left - $wr.Left), ($f.Top - $wr.Top), $w, $hh, [System.Drawing.GraphicsUnit]::Pixel)
    $full.Dispose()
    if (-not $ok) { $g.Dispose(); $bmp.Dispose(); return $null }
  } else {
    $g.CopyFromScreen($f.Left, $f.Top, 0, 0, $bmp.Size)
  }
  $g.Dispose(); $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
  return $f
}

# -Template is one PNG or a folder of them (e.g. dark- and light-theme buttons);
# the best found match across them wins.
function Locate([string]$png, [string]$mark) {
  $ErrorActionPreference = 'Continue'
  $tpls = if (Test-Path -LiteralPath $Template -PathType Container) { Get-ChildItem -LiteralPath $Template -Filter *.png | ForEach-Object FullName } else { @($Template) }
  $best = $null
  foreach ($t in $tpls) {
    $json = & python (Join-Path $here 'studio_locate.py') $png $t --min-score $MinScore --mark $mark 2>&1 | Select-Object -Last 1
    try { $m = $json | ConvertFrom-Json } catch { $m = [pscustomobject]@{ found = $false; score = 0; reason = "locator failed: $json" } }
    $m | Add-Member -NotePropertyName template -NotePropertyValue (Split-Path $t -Leaf) -Force
    if ($null -eq $best -or ($m.found -and -not $best.found) -or ($m.found -eq $best.found -and $m.score -gt $best.score)) { $best = $m }
  }
  if ($null -eq $best) { return [pscustomobject]@{ found = $false; score = 0; reason = "no template PNG at $Template" } }
  if ($tpls.Count -gt 1 -and $best.found) { & python (Join-Path $here 'studio_locate.py') $png (Join-Path $Template $best.template) --min-score $MinScore --mark $mark 2>&1 | Out-Null }
  return $best
}

function Candidates {
  $out = @()
  foreach ($h in [StudioUp1]::TopWindows()) {
    if ([StudioUp1]::Cls($h) -cne 'Chrome_WidgetWin_1') { continue }
    if ([StudioUp1]::Cloaked($h)) { continue }
    $t = [StudioUp1]::Title($h)
    if ($t -notlike '*YouTube Studio*') { continue }
    if ($Marker -and -not $t.Contains($Marker)) { continue }
    if ([StudioUp1]::ProcName($h) -ne 'chrome') { continue }
    if ($Hwnd -ne 0 -and $h.ToInt64() -ne $Hwnd) { continue }
    $out += $h
  }
  return , $out
}

# The automation tab is often not the active tab of its window (a Chrome window's
# title is its active tab's title, so the window then shows some other page -
# possibly another Studio tab). With a marker in the tab's title, find that one
# tab through UI Automation and select it. No coordinates, no keystrokes.
function ActivateMarkedTab([string]$mark) {
  Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
  $AE = [System.Windows.Automation.AutomationElement]
  $winCond = New-Object System.Windows.Automation.PropertyCondition ($AE::ClassNameProperty), 'Chrome_WidgetWin_1'
  $tabCond = New-Object System.Windows.Automation.PropertyCondition ($AE::ControlTypeProperty), ([System.Windows.Automation.ControlType]::TabItem)
  $hits = @()
  foreach ($w in $AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $winCond)) {
    $wh = [IntPtr]$w.Current.NativeWindowHandle
    if ([StudioUp1]::ProcName($wh) -ne 'chrome') { continue }
    foreach ($t in $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)) {
      if ($t.Current.Name.Contains($mark)) { $hits += [pscustomobject]@{ Win = $wh; Tab = $t; Name = $t.Current.Name } }
    }
  }
  if ($hits.Count -ne 1) { Say "  tab search: $($hits.Count) Chrome tabs have '$mark' in their title (need exactly 1)"; return $false }
  $h = $hits[0]
  Say "  selecting tab '$($h.Name)' in window $(Desc $h.Win)"
  $h.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.ElapsedMilliseconds -lt 3000 -and -not [StudioUp1]::Title($h.Win).Contains($mark)) { Start-Sleep -Milliseconds 100 }
  return [StudioUp1]::Title($h.Win).Contains($mark)
}

# Wait until the window's frame has been identical for three reads in a row.
function WaitStable([IntPtr]$h) {
  $prev = [StudioUp1]::Frame($h); $same = 0
  for ($i = 0; $i -lt 40 -and $same -lt 3; $i++) {
    Start-Sleep -Milliseconds 150
    $cur = [StudioUp1]::Frame($h)
    if ([StudioUp1]::Same($cur, $prev)) { $same++ } else { $same = 0; Say "  window moving: $prev -> $cur" }
    $prev = $cur
  }
  return $prev
}

# Wait for the foreground to become a window titled exactly "Open", class #32770.
function WaitForOpenDialog([int]$ms) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.ElapsedMilliseconds -lt $ms) {
    $fg = [StudioUp1]::GetForegroundWindow()
    if ([StudioUp1]::Title($fg) -ceq 'Open' -and [StudioUp1]::Cls($fg) -ceq '#32770') { return $fg }
    Start-Sleep -Milliseconds 100
  }
  # Not foreground: report (never type into) any 'Open' dialog that did appear.
  foreach ($h in [StudioUp1]::TopWindows()) {
    if ([StudioUp1]::Title($h) -ceq 'Open' -and [StudioUp1]::Cls($h) -ceq '#32770') { Say "  an 'Open' dialog exists but is not foreground: $(Desc $h)" }
  }
  return [IntPtr]::Zero
}

function Enc([string]$c) { [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($c)) }

function DescribeDialog([IntPtr]$dlg) {
  $edit = [StudioUp1]::FileNameEdit($dlg); $btn = [StudioUp1]::OpenButton($dlg); $focus = [StudioUp1]::FocusOf($dlg)
  Say "  dialog  $(Desc $dlg) pid=$([StudioUp1]::Pid($dlg)) owner=$(HexOf ([StudioUp1]::Owner($dlg))) frame=$([StudioUp1]::Frame($dlg))"
  Say "  file-name box $(HexOf $edit) (current text '$(if ($edit -ne [IntPtr]::Zero) { [StudioUp1]::GetText($edit) })'); Open button $(HexOf $btn); keyboard focus $(HexOf $focus) ($([StudioUp1]::Cls($focus)))"
  return @{ Edit = $edit; Button = $btn; Focus = $focus }
}

# The paste. Guard -> WM_SETTEXT -> read back -> guard -> Enter (or Open button).
function HandPath([IntPtr]$dlg, [string]$path, [string]$proc, [IntPtr]$owner) {
  $why = [StudioUp1]::Guard($dlg, $proc, $owner)
  if ($why) { return "REFUSED before paste: $why. Typed nothing." }
  $edit = [StudioUp1]::FileNameEdit($dlg)
  # 2026-10-05: the picker cleared the box ~0.3 s after a paste made the moment it appeared (it was still
  # loading its folder view). Let it settle, and paste again (up to 3 tries) if it still clears it.
  Start-Sleep -Milliseconds 1200
  $settled = $false
  for ($try = 1; $try -le 3 -and -not $settled; $try++) {
    $why = [StudioUp1]::Guard($dlg, $proc, $owner)
    if ($why) { return "REFUSED before paste: $why. Typed nothing." }
    [StudioUp1]::SetText($edit, $path)
    $back = [StudioUp1]::GetText($edit)
    if ($back -cne $path) { return "REFUSED: file-name box reads back '$back', not the path. Enter not pressed." }
    Say "  file-name box set and read back OK (paste $try)"
    Start-Sleep -Milliseconds 600
    $settled = ([StudioUp1]::GetText($edit) -ceq $path)
    if (-not $settled) { Say "  the dialog changed the box after paste $try; pasting again" }
  }
  $why = [StudioUp1]::Guard($dlg, $proc, $owner)
  if ($why) { return "REFUSED before Enter: $why. Path was set in the dialog's own box only; Enter not pressed." }
  if ([StudioUp1]::GetText($edit) -cne $path) { return "REFUSED before Enter: file-name box changed. Enter not pressed." }
  if ([StudioUp1]::FocusOf($dlg) -eq $edit) { [StudioUp1]::PressEnter(); Say "  pressed Enter (focus in file-name box)" }
  else {
    $btn = [StudioUp1]::OpenButton($dlg)
    if ($btn -eq [IntPtr]::Zero) { return "REFUSED: focus is not in the file-name box and no Open button found. Enter not pressed." }
    [StudioUp1]::ClickButton($btn); Say "  clicked the dialog's Open button (focus was not in the file-name box)"
  }
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.ElapsedMilliseconds -lt 5000 -and [StudioUp1]::IsWindow($dlg)) { Start-Sleep -Milliseconds 100 }
  if ([StudioUp1]::IsWindow($dlg)) {
    $fg = [StudioUp1]::GetForegroundWindow()
    return "DIALOG_STILL_OPEN after Enter (foreground now $(Desc $fg)) - look at it; nothing else was typed."
  }
  return ""
}

# ---------------------------------------------------------------- self-test
if ($SelfTest) {
  Say "SELFTEST - local WinForms dialogs in a child process; Chrome is not touched."
  $fails = 0
  $ps = (Get-Command powershell.exe).Source
  $fgNow = [StudioUp1]::GetForegroundWindow()
  $why = [StudioUp1]::Guard([IntPtr]::Zero, '', [IntPtr]::Zero)
  if ($why) { Say "NEG 1 PASS: guard refused the current foreground $(Desc $fgNow): $why" } else { Say "NEG 1 FAIL: guard accepted $(Desc $fgNow)"; $fails++ }

  # NEG 2: a message box titled "Open" is also class #32770 - must still be refused.
  $mb = Start-Process $ps -ArgumentList '-NoProfile', '-STA', '-EncodedCommand', (Enc "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show('studio_upload selftest decoy','Open')") -PassThru -WindowStyle Hidden
  $decoy = [IntPtr]::Zero
  for ($i = 0; $i -lt 100 -and $decoy -eq [IntPtr]::Zero; $i++) {
    Start-Sleep -Milliseconds 100
    foreach ($h in [StudioUp1]::TopWindows()) { if ([StudioUp1]::Pid($h) -eq $mb.Id -and [StudioUp1]::Title($h) -ceq 'Open') { $decoy = $h } }
  }
  if ($decoy -eq [IntPtr]::Zero) { Say "NEG 2 FAIL: decoy message box never appeared"; $fails++ }
  else {
    [StudioUp1]::Foreground($decoy) | Out-Null
    $r = HandPath $decoy 'C:\should\never\be\typed.mp4' 'powershell' ([IntPtr]::Zero)
    if ($r -like 'REFUSED before paste*') { Say "NEG 2 PASS: $(Desc $decoy) -> $r" } else { Say "NEG 2 FAIL: $r"; $fails++ }
    [StudioUp1]::CloseWindow($decoy)
  }
  Start-Sleep -Milliseconds 500; if (-not $mb.HasExited) { $mb.Kill() }

  # POS: a real Open dialog gets the path and returns it.
  $dummy = Join-Path $OutDir 'selftest dummy clip.mp4'
  [IO.File]::WriteAllBytes($dummy, [byte[]](1..64))
  $res = Join-Path $OutDir "selftest-result-$stamp.txt"
  $cmd = "Add-Type -AssemblyName System.Windows.Forms; `$d = New-Object System.Windows.Forms.OpenFileDialog; `$d.Title = 'Open'; `$d.InitialDirectory = '$env:USERPROFILE'; `$r = `$d.ShowDialog(); Set-Content -LiteralPath '$res' -Value (`$r.ToString() + '|' + `$d.FileName)"
  $child = Start-Process $ps -ArgumentList '-NoProfile', '-STA', '-EncodedCommand', (Enc $cmd) -PassThru -WindowStyle Hidden
  $dlg = [IntPtr]::Zero
  for ($i = 0; $i -lt 150 -and $dlg -eq [IntPtr]::Zero; $i++) {
    Start-Sleep -Milliseconds 100
    foreach ($h in [StudioUp1]::TopWindows()) { if ([StudioUp1]::Pid($h) -eq $child.Id -and [StudioUp1]::Cls($h) -ceq '#32770' -and [StudioUp1]::Title($h) -ceq 'Open' -and [StudioUp1]::FileNameEdit($h) -ne [IntPtr]::Zero) { $dlg = $h } }
  }
  if ($dlg -eq [IntPtr]::Zero) { Say "POS FAIL: test Open dialog never appeared"; $fails++ }
  else {
    Start-Sleep -Milliseconds 400
    $fgok = [StudioUp1]::Foreground($dlg)
    Say "  test dialog foreground: $fgok"
    DescribeDialog $dlg | Out-Null
    $r = HandPath $dlg $dummy 'powershell' ([IntPtr]::Zero)
    if ($r) { Say "POS FAIL: $r"; $fails++; [StudioUp1]::CloseWindow($dlg) }
    else {
      $child.WaitForExit(5000) | Out-Null
      $got = if (Test-Path $res) { (Get-Content -LiteralPath $res -Raw).Trim() } else { '<no result file>' }
      if ($got -ceq "OK|$dummy") { Say "POS PASS: dialog returned '$got'" } else { Say "POS FAIL: dialog returned '$got'"; $fails++ }
    }
  }
  if (-not $child.HasExited) { $child.Kill() }
  if ($fails) { Done 6 "SELFTEST_FAIL ($fails)" } else { Done 0 'SELFTEST_PASS' }
}

# ---------------------------------------------------------------- find window
$cands = Candidates
if ($cands.Count -eq 0 -and $Marker -and -not $List) {
  Say "no window title has '$Marker' - the marked tab is not the active tab of its window; selecting it"
  if (ActivateMarkedTab $Marker) { Start-Sleep -Milliseconds 300; $cands = Candidates }
}
Say "Studio windows (title has 'YouTube Studio'$(if ($Marker) { " and '$Marker'" })): $($cands.Count)"
foreach ($h in $cands) { Say "  $(Desc $h) frame=$([StudioUp1]::Frame($h)) min=$([StudioUp1]::IsIconic($h)) max=$([StudioUp1]::IsZoomed($h)) dpi=$([StudioUp1]::GetDpiForWindow($h))" }
if ($List) { Done 0 'LISTED' }
if ($cands.Count -eq 0) { Done 1 "NO_STUDIO_WINDOW - make the automation tab the active tab of its window (and set the marker) first. Nothing clicked." }

if (-not $CaptureOnly) {
  if (-not $File) { Done 1 'NO_FILE - pass -File. Nothing clicked.' }
  if (-not [IO.Path]::IsPathRooted($File) -or -not (Test-Path -LiteralPath $File -PathType Leaf)) { Done 1 "FILE_NOT_FOUND '$File'. Nothing clicked." }
  $File = (Resolve-Path -LiteralPath $File).ProviderPath
  Say "file: $File ($([Math]::Round((Get-Item -LiteralPath $File).Length / 1MB, 1)) MB)"
  if (-not (Get-ChildItem -Path $Template -Filter *.png -ErrorAction SilentlyContinue)) { if ($ClickX -lt 0) { Done 1 "NO_TEMPLATE $Template - see the skill (make one from a -CaptureOnly capture) or pass -ClickX/-ClickY/-ExpectFrame. Nothing clicked." } }
}

$target = [IntPtr]::Zero
if ($cands.Count -eq 1) { $target = $cands[0] }
else {
  # Several Studio windows: pick the one that is actually showing "Select files".
  $hits = @()
  foreach ($h in $cands) {
    if ([StudioUp1]::IsIconic($h)) { Say "  $(HexOf $h) minimised - cannot inspect without restoring"; continue }
    $p = Join-Path $OutDir "pick-$($h.ToInt64())-$stamp.png"
    if (-not (Capture $h $p -Print)) { Say "  $(HexOf $h) PrintWindow failed"; continue }
    $m = Locate $p ($p -replace '\.png$', '-mark.png')
    Say "  $(HexOf $h) select-files score $($m.score) found=$($m.found)"
    if ($m.found) { $hits += $h }
  }
  if ($hits.Count -ne 1) { Done 1 "AMBIGUOUS_WINDOW - $($hits.Count) of $($cands.Count) Studio windows show 'Select files'. Use -Marker or -Hwnd. Nothing clicked." }
  $target = $hits[0]
}
Say "target: $(Desc $target)"

# ---------------------------------------------------------------- focus + stabilise
if (-not [StudioUp1]::Foreground($target)) { Done 1 "FOCUS_FAILED - foreground is $(Desc ([StudioUp1]::GetForegroundWindow())). Nothing clicked." }
$frame = WaitStable $target
Say "focused; frame stable at $frame (min=$([StudioUp1]::IsIconic($target)) max=$([StudioUp1]::IsZoomed($target)))"

if ($CaptureOnly) {
  $p = Join-Path $OutDir "capture-$stamp.png"
  $f = Capture $target $p
  Say "capture $p  frame $f  (screen = frame.Left + x, frame.Top + y)"
  Done 0 "CAPTURED $p FRAME $f"
}

# ---------------------------------------------------------------- measure + click
$clicked = $false
for ($try = 1; $try -le 3 -and -not $clicked; $try++) {
  if ($ClickX -ge 0 -and $ClickY -ge 0) {
    if (-not $ExpectFrame) { Done 1 'CLICK_REFUSED - -ClickX/-ClickY need -ExpectFrame from the capture they were measured on. Nothing clicked.' }
    $f = [StudioUp1]::Frame($target)
    if ("$f" -ne $ExpectFrame) { Done 1 "CLICK_REFUSED - window frame is $f, caller measured on $ExpectFrame. Re-capture. Nothing clicked." }
    $x = $ClickX; $y = $ClickY
    Say "caller coordinates ($x,$y) on unchanged frame $f"
  } else {
    $p = Join-Path $OutDir "capture-$stamp-try$try.png"
    $f = Capture $target $p
    $m = Locate $p ($p -replace '\.png$', '-mark.png')
    Say "try $try capture frame $f -> 'Select files' [$($m.template)] score $($m.score) (2nd $($m.second)) at ($($m.x),$($m.y)) scale $($m.scale) found=$($m.found) $($m.reason)"
    Say "  marked capture: $($p -replace '\.png$', '-mark.png')"
    if (-not $m.found) { Done 2 "SELECT_FILES_NOT_FOUND ($($m.reason)) - is Studio's upload dialog open in this window? Nothing clicked." }
    $x = $f.Left + [int]$m.x; $y = $f.Top + [int]$m.y
  }
  $why = [StudioUp1]::ClickChecked($target, $x, $y, $f)
  if ($why) {
    Say "  click refused: $why"
    if ($ClickX -ge 0) { Done 1 "CLICK_REFUSED - $why. Nothing clicked." }
    if ([StudioUp1]::GetForegroundWindow() -ne $target) { [StudioUp1]::Foreground($target) | Out-Null }
    WaitStable $target | Out-Null
    continue
  }
  Say "clicked 'Select files' at screen ($x,$y)"
  $clicked = $true
}
if (-not $clicked) { Done 2 'CLICK_REFUSED 3 times - window kept moving or was covered. Nothing clicked.' }

# ---------------------------------------------------------------- the dialog
$dlg = WaitForOpenDialog $DialogTimeoutMs
if ($dlg -eq [IntPtr]::Zero) { Done 3 "NO_DIALOG within $DialogTimeoutMs ms - foreground is $(Desc ([StudioUp1]::GetForegroundWindow())). Typed nothing." }
$info = DescribeDialog $dlg
$why = [StudioUp1]::Guard($dlg, 'chrome', $target)
if ($why) {
  Say "guard refused: $why"
  if ($DryRun) { [StudioUp1]::CloseWindow($dlg); Say '  (dry run) closed it with WM_CLOSE' }
  Done 4 "GUARD_REFUSED - $why. Typed nothing."
}
Say "guard OK: foreground is exactly 'Open' / #32770 / chrome / owned by the Studio window / has a file-name box"

if ($DryRun) {
  $how = if ($info.Focus -eq $info.Edit) { 'press Enter (focus is in the file-name box)' } else { "click the dialog's Open button $(HexOf $info.Button) (focus is not in the file-name box)" }
  Say "WHATIF: would re-check the guard, WM_SETTEXT '$File' into file-name box $(HexOf $info.Edit), read it back, re-check the guard, then $how."
  [StudioUp1]::CloseWindow($dlg)
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($sw.ElapsedMilliseconds -lt 3000 -and [StudioUp1]::IsWindow($dlg)) { Start-Sleep -Milliseconds 100 }
  $closed = -not [StudioUp1]::IsWindow($dlg); Start-Sleep -Milliseconds 200
  Say "dialog closed with WM_CLOSE (Cancel, no keystroke): $closed; foreground now $(Desc ([StudioUp1]::GetForegroundWindow()))"
  if (-not $closed) { Done 5 'DRYRUN_DIALOG_STILL_OPEN - close it by hand (Cancel). Nothing was typed.' }
  Done 0 'DRYRUN_OK - nothing typed, no file selected'
}

$r = HandPath $dlg $File 'chrome' $target
if ($r) { Done 4 $r }
Say "picker closed; foreground now $(Desc ([StudioUp1]::GetForegroundWindow()))"
Done 0 "FILE_HANDED '$File' - now confirm in Studio by DOM that the upload started (title field present, progress shown)"

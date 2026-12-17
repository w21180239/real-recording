# Move a window onto the Virtual Display Driver screen, in physical pixels.
# Chrome's --window-position is in DIPs laid out at each monitor's scale, so on a mixed-DPI desktop it lands off target.
param([Parameter(Mandatory)][long]$Handle)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\display.ps1"   # also sets per-monitor v2: bounds become physical pixels
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class RecWin {
  public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
}
'@
$v = Select-RecVdd -Displays @(Get-RecDisplays)
Format-RecVdd $v
$h = [IntPtr]$Handle
[RecWin]::ShowWindow($h, 9) | Out-Null   # SW_RESTORE: a maximised window ignores SetWindowPos
# Twice: moving onto a monitor with another DPI makes the window rescale itself after the first move.
foreach ($n in 1, 2) { [RecWin]::SetWindowPos($h, [IntPtr]::Zero, $v.X, $v.Y, $v.Width, $v.Height, 0x0044) | Out-Null; Start-Sleep -Milliseconds 300 }
$r = New-Object RecWin+RECT; [RecWin]::GetWindowRect($h, [ref]$r) | Out-Null
"screen=$($v.DeviceName) bounds=$($v.X),$($v.Y),$($v.Width)x$($v.Height) window=$($r.L),$($r.T),$($r.R),$($r.B)"

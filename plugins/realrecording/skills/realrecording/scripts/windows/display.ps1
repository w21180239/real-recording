# Display detection for the real-desktop mode. Dot-source it: . "$PSScriptRoot\display.ps1"
# Finds the Virtual Display Driver (VDD) output and the ddagrab adapter/output_idx that captures it.
# ddagrab's output_idx is the IDXGIAdapter::EnumOutputs index on the D3D11 device's adapter, so both come from DXGI.

if (-not ('RecDisplay' -as [type])) {
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Collections.Generic;
public class RecOutput { public int Adapter = -1; public string AdapterName; public int OutputIdx = -1; public string DeviceName; public string DeviceString;
  public string MonitorId; public bool Attached; public bool Primary; public int X, Y, Width, Height; public int Dpi; public int ScreenIndex = -1; }
public static class RecDisplay {
  [ComImport, Guid("770aae78-f26f-4dba-a829-253c83d1b387"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IDXGIFactory1 { void SetPrivateData(); void SetPrivateDataInterface(); void GetPrivateData(); void GetParent();
    void EnumAdapters(); void MakeWindowAssociation(); void GetWindowAssociation(); void CreateSwapChain(); void CreateSoftwareAdapter();
    [PreserveSig] int EnumAdapters1(uint i, out IDXGIAdapter1 a); }
  [ComImport, Guid("29038f61-3839-4626-91fd-086879011a05"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IDXGIAdapter1 { void SetPrivateData(); void SetPrivateDataInterface(); void GetPrivateData(); void GetParent();
    [PreserveSig] int EnumOutputs(uint i, out IDXGIOutput o); void GetDesc(); void CheckInterfaceSupport(); [PreserveSig] int GetDesc1(out ADESC d); }
  [ComImport, Guid("ae02eedb-c735-4690-8d52-5a8dc20213aa"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IDXGIOutput { void SetPrivateData(); void SetPrivateDataInterface(); void GetPrivateData(); void GetParent(); [PreserveSig] int GetDesc(out ODESC d); }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct ADESC { [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Desc;
    public uint V, D, S, R; public UIntPtr VM, SM, SSM; public uint LuidLo; public int LuidHi; public uint Flags; }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct ODESC { [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string Name;
    public int L, T, R, B; public int Attached; public int Rot; public IntPtr Mon; }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct DD { public int cb;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string Name; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Str; public int Flags;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Id; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Key; }
  [DllImport("dxgi.dll")] static extern int CreateDXGIFactory1(ref Guid g, out IDXGIFactory1 f);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool EnumDisplayDevices(string d, uint i, ref DD dd, uint f);
  [DllImport("shcore.dll")] static extern int GetDpiForMonitor(IntPtr m, int t, out uint x, out uint y);
  [DllImport("user32.dll")] public static extern IntPtr SetProcessDpiAwarenessContext(IntPtr c);
  [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);

  public static List<RecOutput> Enumerate() {
    var list = new List<RecOutput>(); var byName = new Dictionary<string, RecOutput>(StringComparer.OrdinalIgnoreCase);
    for (uint i = 0; ; i++) {   // every display device, including inactive ones (lid closed, disabled)
      var dd = new DD(); dd.cb = Marshal.SizeOf(typeof(DD)); if (!EnumDisplayDevices(null, i, ref dd, 0)) break;
      var o = new RecOutput { DeviceName = dd.Name, DeviceString = dd.Str, Attached = (dd.Flags & 1) != 0, Primary = (dd.Flags & 4) != 0 };
      var mon = new DD(); mon.cb = Marshal.SizeOf(typeof(DD)); if (EnumDisplayDevices(dd.Name, 0, ref mon, 0)) o.MonitorId = mon.Id;
      list.Add(o); byName[dd.Name] = o;
    }
    var g = typeof(IDXGIFactory1).GUID; IDXGIFactory1 f;
    if (CreateDXGIFactory1(ref g, out f) != 0) return list;
    for (uint a = 0; ; a++) {
      IDXGIAdapter1 ad; if (f.EnumAdapters1(a, out ad) != 0) break; ADESC d; ad.GetDesc1(out d);
      for (uint n = 0; ; n++) {
        IDXGIOutput op; if (ad.EnumOutputs(n, out op) != 0) break; ODESC od; op.GetDesc(out od);
        RecOutput o; if (!byName.TryGetValue(od.Name, out o)) { o = new RecOutput { DeviceName = od.Name }; list.Add(o); byName[od.Name] = o; }
        if (o.Adapter >= 0) continue;   // the same output can show up under a second adapter entry; keep the first
        o.Adapter = (int)a; o.AdapterName = d.Desc; o.OutputIdx = (int)n; o.Attached = od.Attached != 0;
        o.X = od.L; o.Y = od.T; o.Width = od.R - od.L; o.Height = od.B - od.T;
        uint dx, dy; if (od.Mon != IntPtr.Zero && GetDpiForMonitor(od.Mon, 0, out dx, out dy) == 0) o.Dpi = (int)dx;
      }
    }
    return list;
  }
}
'@
}
# Per-monitor v2: DXGI coordinates, Screen bounds and form bounds are physical pixels.
[RecDisplay]::SetProcessDpiAwarenessContext([IntPtr](-4)) | Out-Null
[RecDisplay]::SetThreadDpiAwarenessContext([IntPtr](-4)) | Out-Null

function Get-RecDisplays {
    Add-Type -AssemblyName System.Windows.Forms
    $screens = [System.Windows.Forms.Screen]::AllScreens
    foreach ($o in [RecDisplay]::Enumerate()) {
        for ($i = 0; $i -lt $screens.Count; $i++) { if ($screens[$i].DeviceName -eq $o.DeviceName) { $o.ScreenIndex = $i } }
        $o
    }
}

function Test-RecIsVdd($o) { $o.DeviceString -like '*Virtual Display*' -or $o.MonitorId -match 'MTT1337' }

# Pure selection over an enumeration (live or mock). Returns the VDD plus ordered ddagrab candidates; throws with a fix when unusable.
function Select-RecVdd {
    param([Parameter(Mandatory)][object[]]$Displays)
    $vdd = @($Displays | Where-Object { Test-RecIsVdd $_ })
    if (-not $vdd) {
        throw "REC_NO_VDD: no Virtual Display Driver device. Fix: install it from https://github.com/VirtualDrivers/Virtual-Display-Driver (then check: Get-PnpDevice -FriendlyName '*Virtual Display*')"
    }
    $live = @($vdd | Where-Object { $_.Attached -and $_.Adapter -ge 0 -and $_.OutputIdx -ge 0 })
    if (-not $live) {
        throw "REC_VDD_INACTIVE: $($vdd[0].DeviceName) exists but is not part of the desktop. Fix: Get-PnpDevice -FriendlyName '*Virtual Display*' | Format-List Status, InstanceId; if Status is not OK run elevated: pnputil /enable-device '<InstanceId>'; if OK, extend the desktop: DisplaySwitch.exe /extend"
    }
    $v = $live[0]
    # Detected pair first, then every other active output: same adapter first, then by adapter index.
    $others = @($Displays | Where-Object { $_ -ne $v -and $_.Attached -and $_.Adapter -ge 0 -and $_.OutputIdx -ge 0 } |
        Sort-Object @{ e = { $_.Adapter -ne $v.Adapter } }, @{ e = { $_.Adapter } }, @{ e = { $_.OutputIdx } })
    $cands = @([pscustomobject]@{ Adapter = $v.Adapter; OutputIdx = $v.OutputIdx; DeviceName = $v.DeviceName }) +
        @($others | ForEach-Object { [pscustomobject]@{ Adapter = $_.Adapter; OutputIdx = $_.OutputIdx; DeviceName = $_.DeviceName } })
    [pscustomobject]@{
        DeviceName = $v.DeviceName; Adapter = $v.Adapter; AdapterName = $v.AdapterName; OutputIdx = $v.OutputIdx
        ScreenIndex = $v.ScreenIndex; X = $v.X; Y = $v.Y; Width = $v.Width; Height = $v.Height; Dpi = $v.Dpi
        Others = @($Displays | Where-Object { $_ -ne $v -and $_.Attached } | ForEach-Object { $_.DeviceName })
        Candidates = $cands
    }
}

function Format-RecVdd($v) {
    "vdd: device=$($v.DeviceName) adapter=$($v.Adapter) output_idx=$($v.OutputIdx) screen=$($v.ScreenIndex) bounds=$($v.X),$($v.Y),$($v.Width)x$($v.Height) dpi=$($v.Dpi) others=[$($v.Others -join ',')]"
}

# ffmpeg input args for ddagrab on an explicit D3D11 adapter (d3d11va device string = DXGI adapter index).
function Get-RecDdagrabArgs([int]$Adapter, [int]$OutputIdx, [int]$Fps, [string]$Tail = '') {
    '-init_hw_device', "d3d11va=hc:$Adapter", '-filter_hw_device', 'hc',
    '-filter_complex', "ddagrab=output_idx=$($OutputIdx):framerate=$($Fps),hwdownload,format=bgra$Tail[v]", '-map', '[v]'
}

# Flash the VDD screen black/white and grab ~1.5 s from one candidate: captured luma must swing, so the
# candidate shows the VDD and not another screen. ddagrab can block forever on a dead output, hence the timeout.
function Test-RecCandidate {
    param([Parameter(Mandatory)]$Vdd, [Parameter(Mandatory)]$Candidate, [int]$TimeoutSec = 10)
    Add-Type -AssemblyName System.Windows.Forms
    if (-not ('RecFlash' -as [type])) {
        Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing, System.ComponentModel.Primitives, System.Windows.Forms.Primitives -TypeDefinition @'
public class RecFlash : System.Windows.Forms.Form {
  protected override bool ShowWithoutActivation { get { return true; } }
  protected override System.Windows.Forms.CreateParams CreateParams { get { var p = base.CreateParams; p.ExStyle |= 0x08000088; return p; } } // NOACTIVATE|TOOLWINDOW|TOPMOST
}
'@
    }
    $form = New-Object RecFlash
    $form.StartPosition = 'Manual'; $form.FormBorderStyle = 'None'; $form.ShowInTaskbar = $false; $form.TopMost = $true; $form.BackColor = 'Black'
    $form.Bounds = [System.Drawing.Rectangle]::new($Vdd.X, $Vdd.Y, $Vdd.Width, $Vdd.Height); $form.Show()
    $timer = New-Object System.Windows.Forms.Timer; $timer.Interval = 150
    $timer.Add_Tick({ $form.BackColor = if ($form.BackColor.R -eq 0) { 'White' } else { 'Black' } }); $timer.Start()
    $psi = [Diagnostics.ProcessStartInfo]::new('ffmpeg'); $psi.UseShellExecute = $false; $psi.RedirectStandardError = $true; $psi.RedirectStandardOutput = $true
    $a = @('-hide_banner', '-loglevel', 'info') + (Get-RecDdagrabArgs $Candidate.Adapter $Candidate.OutputIdx 10 ',scale=64:-1,signalstats,metadata=print:key=lavfi.signalstats.YAVG') + @('-frames:v', '15', '-f', 'null', '-')
    foreach ($x in $a) { $psi.ArgumentList.Add($x) }
    $sw = [Diagnostics.Stopwatch]::StartNew(); while ($sw.ElapsedMilliseconds -lt 400) { [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
    $p = [Diagnostics.Process]::Start($psi); $errTask = $p.StandardError.ReadToEndAsync(); $null = $p.StandardOutput.ReadToEndAsync()
    $sw.Restart()
    while (-not $p.HasExited -and $sw.Elapsed.TotalSeconds -lt $TimeoutSec) { [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
    $timer.Stop(); $form.Close(); $form.Dispose()
    if (-not $p.HasExited) { $p.Kill($true); $p.WaitForExit(); return [pscustomobject]@{ Ok = $false; Reason = "stalled (no frames in $TimeoutSec s)"; Range = $null } }
    $y = @([regex]::Matches($errTask.Result, 'YAVG=([\d.]+)') | ForEach-Object { [double]$_.Groups[1].Value })
    if ($y.Count -lt 5) { return [pscustomobject]@{ Ok = $false; Reason = "ffmpeg exit=$($p.ExitCode) frames=$($y.Count)"; Range = $null } }
    $m = $y | Measure-Object -Minimum -Maximum; $range = [math]::Round($m.Maximum - $m.Minimum, 1)
    [pscustomobject]@{ Ok = $range -ge 60; Reason = "frames=$($y.Count) luma_swing=$range"; Range = $range }
}

# Verify candidates in order; returns the first that sees the VDD flash, or throws.
function Confirm-RecCapture {
    param([Parameter(Mandatory)]$Vdd, [object[]]$Candidates = $Vdd.Candidates)
    foreach ($c in $Candidates) {
        $r = Test-RecCandidate -Vdd $Vdd -Candidate $c
        Write-Host "check: adapter=$($c.Adapter) output_idx=$($c.OutputIdx) ($($c.DeviceName)) $(if ($r.Ok) { 'OK' } else { 'FAIL' }) $($r.Reason)"
        if ($r.Ok) { return $c }
    }
    throw "REC_CHECK_FAILED: no ddagrab output shows the VDD screen ($($Vdd.DeviceName)). Is the display asleep or the session locked?"
}

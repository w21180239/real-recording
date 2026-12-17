# Print the Virtual Display Driver output: device, physical bounds, DPI, screen index and ddagrab adapter/output_idx.
# -Check also flashes the VDD and confirms which ddagrab output captures it. -MockJson selects from a saved enumeration.
param([switch]$Check, [switch]$Json, [string]$MockJson)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\display.ps1"
$all = if ($MockJson) { Get-Content -Raw $MockJson | ConvertFrom-Json } else { @(Get-RecDisplays) }
$v = Select-RecVdd -Displays $all
if ($Json) { $v | ConvertTo-Json -Depth 4 } else { Format-RecVdd $v }
if ($Check) { $c = Confirm-RecCapture -Vdd $v; "confirmed: adapter=$($c.Adapter) output_idx=$($c.OutputIdx)" }

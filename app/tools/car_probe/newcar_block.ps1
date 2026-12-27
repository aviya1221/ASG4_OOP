# S14y12: one command for the new-car block (app/tools/newcar_block.py). Run from the repo root:
#   .\app\tools\car_probe\newcar_block.ps1 [-Car WL_FPV_CAR_xxxx] [-Charge full] [-Stages board,start,straight,circles] [-DryRun]
# -Car: the car's WiFi name, default the new car WL_FPV_CAR_99477506 (2026-12-16). -Car '': the one WL_FPV_CAR_* in range;
#   with none or several in range it stops and lists them. A missing WiFi profile (open network) is added.
# Refuses to start while another program is on the car or a benchmark / replay loads the CPU (-Force: start anyway).
# Keep the car OFF: after all the checks a window says when to switch it on, and goes on by itself once its WiFi is in range.
# -Block2: the follow-up block (~2-3 min): 3 straights with 3 wheel middles, then full-lock circles at 22 %.
# -Block3: 3 straights with the wheel 12 / 16 / 20 units left, then a 60 s lap (s14y10, cap 30 %), ~3 min.
# -Block4: two 60 s laps, s14y10 then s14y10_hold19 (speed 19 instead of 16 while the lane is lost), ~3 min.
# -Block5: one 150 s drive (~7 laps), s14y10 with the two hold rules of 2026-12-21, ~4 min with the set-up.
# -Block7: one 150 s drive, s14y10b (trial of 2026-12-22: grace in bends too, block 6 zig-zag), ~4 min with the set-up.
# -Block8: the trial drive of s14y10b_u2hold (S14y16, longer hold in U2): 270 s of driving, under 6 min in all. After Space the
#   screen says whether the longer hold was on just before. Full charge before each block; count the U2 passes on the video.
# -DryRun: the same sequence on the sim car, WiFi untouched.
param([string]$Car = 'WL_FPV_CAR_99477506', [string]$Charge = 'full', [string[]]$Stages = @('board', 'start', 'straight', 'circles'),
      [switch]$Block2, [switch]$Block3, [switch]$Block4, [switch]$Block5, [switch]$Block7, [switch]$Block8, [switch]$DryRun, [switch]$Force)
if ($Block2) { $Stages = @('trim', 'circles22') }
if ($Block3) { $Stages = @('trim', 'lap') }
if ($Block4 -or $Block5 -or $Block7) { $Stages = @('lap') }
if ($Block8) { $Stages = @('u2trial') }
$py = "$PWD\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "run from the repo root (no $py)" }
$opts = @('--charge', $Charge, '--stages', ($Stages -join ','))
if ($Block3) { $opts += '--trims=-12,-16,-20' }
if ($Block4) { $opts += '--profile', 's14y10,s14y10_hold19' }
if ($Block5) { $opts += '--profile', 's14y10', '--lap-s', '150' }
if ($Block7) { $opts += '--profile', 's14y10b', '--lap-s', '150' }
if ($Block8) { $opts += '--profile', 's14y10b_u2hold', '--lap-s', '270' }
if ($DryRun) { & $py -m app.tools.newcar_block --sim @opts; exit $LASTEXITCODE }
$procs = @(Get-CimInstance Win32_Process -Filter "Name like 'python%'")
$onCar = @($procs | Where-Object { $_.CommandLine -match '--source real|app\.training\.sysid|app\.tools\.(pink|newcar)_block' })
if ($onCar) { Write-Host "another program is using the car (pid $($onCar.ProcessId -join ', ')): close it first" -ForegroundColor Red; exit 1 }
$busy = @($procs | Where-Object { $_.CommandLine -match 'regress_matrix|app\.training\.(benchmark|tune)|replay_race|label_pink|pytest' })
if ($busy -and -not $Force) {
    Write-Host "the CPU is busy; wait for these to finish, or use -Force:" -ForegroundColor Red
    $busy | ForEach-Object { Write-Host "  pid $($_.ProcessId): $(($_.CommandLine -split ' -m ')[-1])" }
    exit 1
}
& $py -m app.tools.newcar_block --check @opts
if ($LASTEXITCODE -ne 0) { Write-Host 'the lap pipeline does not start: no WiFi change, no drive' -ForegroundColor Red; exit 1 }
$net = if ($Car) { $Car } else { 'WL_FPV_CAR_' }   # every check is done: only now does the car have to be on
& $py -m app.tools.newcar_block --wait-car $net @opts
if ($LASTEXITCODE -ne 0) { Write-Host 'the car was not found or the wait was stopped: no WiFi change, no drive' -ForegroundColor Red; exit 1 }
if (-not $Car) {   # networks in range (Windows' last scan)
    $seen = @(netsh wlan show networks | Select-String '^SSID \d+ : (WL_FPV_CAR_\S+)' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Sort-Object -Unique)
    if ($seen.Count -ne 1) {
        Write-Host "car WiFi networks in range: $(if ($seen) { $seen -join ', ' } else { 'none' })" -ForegroundColor Red
        Write-Host 'turn on only the new car (and wait ~20 s), or pass -Car <name>' -ForegroundColor Red
        exit 1
    }
    $Car = $seen[0]
}
Write-Host "car: $Car"
if (-not (netsh wlan show profiles | Select-String ([regex]::Escape($Car)))) {   # first time on this car: an open-network profile
    $xml = Join-Path $env:TEMP "$Car.xml"
    @"
<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
 <name>$Car</name>
 <SSIDConfig><SSID><name>$Car</name></SSID></SSIDConfig>
 <connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
 <MSM><security><authEncryption><authentication>open</authentication><encryption>none</encryption><useOneX>false</useOneX></authEncryption></security></MSM>
</WLANProfile>
"@ | Set-Content -Encoding UTF8 $xml
    netsh wlan add profile filename="$xml" interface="Wi-Fi" user=current | Out-Null
    Remove-Item $xml
    Write-Host "added a WiFi profile for $Car"
}
& (Join-Path $PSScriptRoot 'car_hop.ps1') -Car $Car -Module app.tools.newcar_block -Out newcar_block.json -ProbeArgs ((@('--car', $Car) + $opts) -join ' ')

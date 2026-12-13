# S14y6: one command for the pink-board block (app/tools/pink_block.py). Run from the repo root:
#   .\app\tools\car_probe\pink_block.ps1 [-Car WL_FPV_CAR_64933830] [-Cap 20] [-LapS 60] [-Profile race_default]
#       [-Stages left,right] [-Speed 16] [-DriveS 20] [-DryRun] [-Force]      (-LapS 0: no lap, e.g. a blank board)
# Refuses to start while a benchmark / replay loads the CPU (-Force: start anyway) or another program is on the car.
# It stops no other program: the web server on port 8000 can stay up. car_hop.ps1 owns the WiFi and always returns home.
# -DryRun: the same sequence on the sim car, WiFi untouched.
param([string]$Car = 'WL_FPV_CAR_64933830', [double]$Cap = 20, [double]$LapS = 60, [string]$Profile = 'race_default',
      [double]$Speed = 16, [double]$DriveS = 20, [string[]]$Stages = @('board', 'lap', 'floor', 'left', 'right'), [switch]$DryRun, [switch]$Force)
$py = "$PWD\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "run from the repo root (no $py)" }
$inv = [Globalization.CultureInfo]::InvariantCulture
$opts = @('--speed', $Speed.ToString($inv), '--drive-s', $DriveS.ToString($inv), '--cap', $Cap.ToString($inv), '--lap-s', $LapS.ToString($inv), '--profile', $Profile, '--stages', ($Stages -join ','))
if ($DryRun) { & $py -m app.tools.pink_block --sim @opts; exit $LASTEXITCODE }
$procs = @(Get-CimInstance Win32_Process -Filter "Name like 'python%'")
$onCar = @($procs | Where-Object { $_.CommandLine -match '--source real|app\.training\.sysid|app\.tools\.pink_block' })
if ($onCar) { Write-Host "another program is using the car (pid $($onCar.ProcessId -join ', ')): close it first" -ForegroundColor Red; exit 1 }
$busy = @($procs | Where-Object { $_.CommandLine -match 'regress_matrix|app\.training\.(benchmark|tune)|replay_race|label_pink|pytest' })
if ($busy -and -not $Force) {
    Write-Host "the CPU is busy; wait for these to finish, or use -Force:" -ForegroundColor Red
    $busy | ForEach-Object { Write-Host "  pid $($_.ProcessId): $(($_.CommandLine -split ' -m ')[-1])" }
    exit 1
}
& $py -m app.tools.pink_block --check @opts
if ($LASTEXITCODE -ne 0) { Write-Host 'the drive pipeline does not start: no WiFi change, no drive' -ForegroundColor Red; exit 1 }
& (Join-Path $PSScriptRoot 'car_hop.ps1') -Car $Car -Module app.tools.pink_block -Out s14y6_block.json -ProbeArgs ($opts -join ' ')

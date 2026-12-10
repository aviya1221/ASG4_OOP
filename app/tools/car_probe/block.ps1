# S15e: one command for a car block. Run from the repo root:
#   .\app\tools\car_probe\block.ps1 -Profile s14g5 [-ServeS 330] [-Beeps '120:1,240:2,300:3'] [-Cap 30] [-DryRun]
# 1. kills every running web server (python ... app.web.server, and a python listening on port 8000), checks the port is free
# 2. refuses a profile not in app/control/config/profiles.yaml (before any WiFi change), prints the list
# 3. car_hop.ps1 -Module app.web.server -ProbeArgs '--source real --profile <name>' (car_hop owns the WiFi hop and
#    always returns to the home WiFi); -DryRun: the same on this laptop with --source sim, WiFi untouched
# 4. verifies GET /api/profiles: current == <name>; else POST /api/profile/<name> once; still wrong -> long beep,
#    red line, server stopped, no drive
# 5. the page's cap (keys 1-0) is client-side (every page message carries it): printed as a reminder, not set here
# 6. green READY line, opens http://localhost:8000
# Log: data\raw\s13a\block.log (+ car_hop.log / serve_out.txt / serve_err.txt from car_hop).
param([Parameter(Mandatory = $true)][string]$Profile, [int]$ServeS = 330, [string]$Beeps = '120:1,240:2,300:3',
      [int]$Cap = 30, [switch]$DryRun, [int]$ReadyTimeoutS = 90, [string]$OutDir = 'data\raw\s13a')
$ErrorActionPreference = 'Stop'
$Port = 8000   # car_hop and the page use 8000
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = "$PWD\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "run from the repo root (no $py)" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$blog = Join-Path $OutDir 'block.log'
function BLog($m, $color = 'Gray') { $l = "$(Get-Date -Format HH:mm:ss.fff) [block] $m"; Add-Content -Path $blog -Value $l; Write-Host $l -ForegroundColor $color }
function Fail($m) { BLog "FAIL: $m" 'Red'; [console]::Beep(400, 1500); exit 1 }
Remove-Item $blog -ErrorAction SilentlyContinue

# --- 2. the profile must exist (checked first: nothing is killed or switched for a typo) ---
$plist = & $py -c "from app.control.profiles import load_profiles; p, d = load_profiles(); print('\n'.join(f'{n}`t{v.config.name}' for n, v in p.items()))"
if ($LASTEXITCODE -ne 0) { Fail 'could not load app/control/config/profiles.yaml' }
$known = @{}; foreach ($l in $plist) { $n, $c = $l -split "`t"; $known[$n] = $c }
if (-not $known.ContainsKey($Profile)) { Fail "unknown profile '$Profile'; known: $(($known.Keys | Sort-Object) -join ', ')" }
BLog "profile $Profile = $($known[$Profile])"

# --- 1. kill every old server ---
function Get-Servers {
    $byCmd = @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'app\.web\.server' })
    $byPort = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Get-CimInstance Win32_Process -Filter "ProcessId = $($_.OwningProcess)" })
    @($byCmd + $byPort | Where-Object { $_ } | Sort-Object ProcessId -Unique)
}
foreach ($p in Get-Servers) {
    if ($p.Name -notlike 'python*') { Fail "port $Port is held by $($p.Name) (pid $($p.ProcessId)), not a python server: close it by hand" }
    BLog "kill old server pid $($p.ProcessId): $($p.CommandLine)" 'Yellow'
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
for ($i = 0; $i -lt 20 -and @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue).Count; $i++) { Start-Sleep -Milliseconds 250 }
if (@(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue).Count) { Fail "port $Port still in use after the kill" }
BLog "port $Port free"

# --- 4. verify the profile the server runs (called by car_hop once the server process started) ---
$blockState = @{ ready = $false }
$verify = {
    param($ServerPid)
    $want = $Profile
    $api = "http://127.0.0.1:$Port/api"
    $d = $null; $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt $ReadyTimeoutS) {
        if (-not (Get-Process -Id $ServerPid -ErrorAction SilentlyContinue)) { BLog "server pid $ServerPid exited during start (see serve_err.txt)" 'Red'; break }
        try { $d = Invoke-RestMethod -Uri "$api/profiles" -TimeoutSec 2; break } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $d) { BLog "server not up after $ReadyTimeoutS s" 'Red'; [console]::Beep(400, 1500); return $false }
    BLog "server up after $([int]((Get-Date) - $t0).TotalSeconds) s, current = $($d.current)"
    if ($d.current -ne $want) {
        BLog "current '$($d.current)' != '$want': POST /api/profile/$want" 'Yellow'
        try { $r = Invoke-RestMethod -Method Post -Uri "$api/profile/$want" -TimeoutSec 15; BLog "set_profile: ok=$($r.ok) $($r.message)" } catch { BLog "set_profile failed: $_" 'Red' }
        try { $d = Invoke-RestMethod -Uri "$api/profiles" -TimeoutSec 3 } catch { $d = @{ current = "(no answer: $_)" } }
    }
    if ($d.current -ne $want) { BLog "PROFILE WRONG: server runs '$($d.current)', wanted '$want'. No drive." 'Red'; [console]::Beep(400, 1500); return $false }
    $cfg = ($d.profiles | Where-Object name -eq $want).config
    $blockState.ready = $true
    BLog "READY: profile $want (config $(Split-Path -Leaf $cfg)), cap $Cap %" 'Green'
    BLog "page cap is set in the page (default 60 %): press key $(if ($Cap -ge 100) { 0 } else { [int][math]::Floor($Cap / 10) }) for $Cap %" 'Yellow'
    Start-Process "http://localhost:$Port"
    return $true
}

# --- 3. start through car_hop (WiFi hop + serve + beeps + stop + home WiFi) ---
$src = if ($DryRun) { 'sim' } else { 'real' }
BLog "start: car_hop -Module app.web.server -ServeS $ServeS -Beeps '$Beeps' --source $src --profile $Profile$(if ($DryRun) { ' (dry run, no WiFi change)' })"
$hop = @{ Module = 'app.web.server'; ServeS = $ServeS; Beeps = $Beeps; ProbeArgs = "--source $src --profile $Profile"; OutDir = $OutDir; OnReady = $verify }
if ($DryRun) { $hop.NoWifi = $true }
$ErrorActionPreference = 'Continue'
& (Join-Path $dir 'car_hop.ps1') @hop
if (-not $blockState.ready) { Fail "no drive: the server never ran profile $Profile (log $blog)" }
BLog "block over (server stopped after $ServeS s); bundles in races\" 'Green'

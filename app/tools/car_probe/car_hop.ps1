# S13a: connect to the car AP, run one probe script (-Probe, next to this file), ALWAYS return to the home WiFi.
# Run from the repo root: .\app\tools\car_probe\car_hop.ps1 -Probe car_latency.py -Out car_latency5.json [-ProbeArgs '--jitter-only']
#   or a repo module: .\app\tools\car_probe\car_hop.ps1 -Module app.training.sysid -Out sysid_mat1.json
# Outputs (log, JSON, captures) go to data\raw\s13a (gitignored).
param([string]$Car = 'WL_FPV_CAR_64933830', [string]$HomeNet = '', [string]$Probe = 'car_failsafe.py', [string]$Out = 'car_probe_out.json', [string]$OutDir = 'data\raw\s13a', [string]$ProbeArgs = '', [string]$Module = '')
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
New-Item -ItemType Directory -Force $OutDir | Out-Null
$log = Join-Path $OutDir 'car_hop.log'
function Log($m) { "$(Get-Date -Format HH:mm:ss.fff) $m" | Tee-Object -FilePath $log -Append }
Remove-Item $log -ErrorAction SilentlyContinue
if (-not $HomeNet) { $HomeNet = ((netsh wlan show interfaces | Select-String '^\s+SSID\s+:' | Select-Object -First 1).ToString() -replace '^\s+SSID\s+:\s*', '').Trim() }
if (-not $HomeNet -or $HomeNet -eq $Car) { throw 'Connect to your normal WiFi first (or pass -HomeNet); refusing to start without a network to return to.' }
try {
    Log "connect $Car"
    netsh wlan connect name="$Car" ssid="$Car" interface="Wi-Fi" | Out-Null
    $gw = $null
    for ($i = 0; $i -lt 45 -and -not $gw; $i++) {
        Start-Sleep -Milliseconds 700
        if ($i -eq 15 -or $i -eq 30) { Log "retry connect"; netsh wlan connect name="$Car" ssid="$Car" interface="Wi-Fi" | Out-Null }   # S13b: the first connect often does not take
        $cfg = Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi' -ErrorAction SilentlyContinue
        $ssid = "$(netsh wlan show interfaces | Select-String '^\s+SSID\s+:' | Select-Object -First 1)"   # "" while the interface is between networks
        if ($ssid -match [regex]::Escape($Car) -and $cfg.IPv4DefaultGateway -and $cfg.IPv4Address.IPAddress -like '172.16.11.*') { $gw = $cfg.IPv4DefaultGateway.NextHop }
    }
    Log "ssid line: $ssid"
    Log "ip: $($cfg.IPv4Address.IPAddress) gw: $gw"
    netsh wlan show interfaces | Out-File (Join-Path $OutDir 'car_iface.txt')
    if (-not $gw) {
        $ip = $cfg.IPv4Address.IPAddress
        Log "no gateway; ipconfig:"; ipconfig /all | Out-File (Join-Path $OutDir 'car_ipconfig.txt')
        if ($ip -like '172.16.11.*') { $gw = '172.16.11.1'; Log "guess gw $gw" } else { Log "NOT on the car AP, abort probe" }
    }
    if ($gw) {
        $ping = Test-Connection $gw -Count 5 -TimeoutSeconds 1 -ErrorAction SilentlyContinue
        Log ("ping ok {0}/20, ms: {1}" -f @($ping | Where-Object Status -eq 'Success').Count, (($ping | ForEach-Object Latency) -join ','))
        $target = if ($Module) { @('-m', $Module) } else { @('-I', (Join-Path $dir $Probe)) }   # -Module: repo package (cwd = repo root)
        & "$PWD\.venv\Scripts\python.exe" -X faulthandler @target $gw (Join-Path (Resolve-Path $OutDir) $Out) @($ProbeArgs -split ' ' | Where-Object { $_ }) 2>&1 | ForEach-Object { Log $_ }; Log "python exit=$LASTEXITCODE"
        arp -a | Out-File (Join-Path $OutDir 'car_arp.txt')
    }
} catch { Log "ERROR $_" }
finally {
    Log "back to $HomeNet"
    netsh wlan connect name="$HomeNet" ssid="$HomeNet" interface="Wi-Fi" | Out-Null
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if (Test-Connection 1.1.1.1 -Count 1 -TimeoutSeconds 1 -Quiet) { Log "internet back"; break }
    }
}












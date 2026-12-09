# 查看四个服务端口、健康检查与一键启动器记录的 PID。
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AgentDir = $PSScriptRoot
$PidFile = Join-Path $AgentDir '.start-all.pids'
$Services = [ordered]@{
    ollama   = 11435
    backend  = 5005
    ai       = 8100
    frontend = 8888
}
$HealthUrls = @{
    ollama   = 'http://127.0.0.1:11435/api/version'
    backend  = 'http://127.0.0.1:5005/index.html'
    ai       = 'http://127.0.0.1:8100/health'
    frontend = 'http://127.0.0.1:8888/'
}

function Load-PidMap {
    $map = @{}
    if (-not (Test-Path $PidFile)) { return $map }
    try {
        $raw = Get-Content -Path $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $raw.PSObject.Properties) {
            $map[[string]$prop.Name] = @($prop.Value | ForEach-Object { [int]$_ })
        }
    } catch { }
    return $map
}

function Get-ListenerPids([int]$Port) {
    $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($conns.Count -eq 0) { return @() }
    return @($conns | ForEach-Object { [int]$_.OwningProcess } | Sort-Object -Unique)
}

function Test-Http200([string]$Url) {
    $code = & curl.exe --noproxy '*' -s -o NUL -w '%{http_code}' $Url 2>$null
    return ([string]$code -eq '200')
}

$pidMap = Load-PidMap
$rows = @()
foreach ($name in $Services.Keys) {
    $listeners = @(Get-ListenerPids $Services[$name])
    $recorded = @()
    if ($pidMap.ContainsKey($name)) { $recorded = @($pidMap[$name]) }
    $health = if (Test-Http200 $HealthUrls[$name]) { 'OK' } else { 'FAIL' }
    $state = if ($listeners.Count -gt 0) { 'LISTENING' } else { 'STOPPED' }
    $rows += [pscustomobject]@{
        服务 = $name
        端口 = $Services[$name]
        状态 = $state
        健康 = $health
        监听PID = ($listeners -join ',')
        记录PID = ($recorded -join ',')
    }
}

Write-Host '=== 一键启动服务总览 ===' -ForegroundColor Cyan
$rows | Format-Table -AutoSize
Write-Host ("PID 记录文件：{0}" -f $PidFile)
if (@($rows | Where-Object { $_.健康 -ne 'OK' }).Count -gt 0) { exit 2 }
Write-Host '全部服务健康。' -ForegroundColor Green

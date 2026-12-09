# 一键停止全部服务：只停止 .start-all.pids 中记录且命令行匹配的进程。
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AgentDir = $PSScriptRoot
$PidFile = Join-Path $AgentDir '.start-all.pids'
$Ports = [ordered]@{ ollama = 11435; backend = 5005; ai = 8100; frontend = 8888 }

function Load-PidMap {
    $map = @{}
    if (-not (Test-Path $PidFile)) { return $map }
    try {
        $raw = Get-Content -Path $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $raw.PSObject.Properties) {
            $map[[string]$prop.Name] = @($prop.Value | ForEach-Object { [int]$_ })
        }
    } catch {
        Write-Host "警告：无法读取 PID 记录 $PidFile。" -ForegroundColor Yellow
    }
    return $map
}

function Test-PidMatchesService([string]$Name, $Process) {
    $cmd = [string]$Process.CommandLine
    $procName = [string]$Process.Name
    switch ($Name) {
        'ollama'   { return ($procName -like 'ollama*' -or $cmd -like '*launch-service.ps1* ollama*') }
        'backend'  { return ($procName -like 'Admin.NET.Web.Entry*' -or $cmd -like '*Admin.NET.Web.Entry.dll*' -or $cmd -like '*launch-service.ps1* backend*') }
        'ai'       { return ($cmd -like '*uvicorn*app.main:app*' -or $cmd -like '*python*uvicorn*' -or $cmd -like '*launch-service.ps1* ai*') }
        'frontend' { return ($cmd -like '*vite*' -or $procName -like 'npm*' -or $cmd -like '*launch-service.ps1* frontend*') }
        default    { return $false }
    }
}

function Get-ListenerPids([int]$Port) {
    $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($conns.Count -eq 0) { return @() }
    return @($conns | ForEach-Object { [int]$_.OwningProcess } | Sort-Object -Unique)
}

$pidMap = Load-PidMap
if ($pidMap.Count -eq 0) {
    Write-Host "没有 PID 记录（$PidFile），无需停止。" -ForegroundColor Yellow
    exit 0
}

Write-Host '=== 按 PID 记录停止服务 ===' -ForegroundColor Cyan
foreach ($name in $pidMap.Keys) {
    $pids = @($pidMap[$name] | Sort-Object -Descending -Unique)
    foreach ($pidValue in $pids) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$pidValue" -ErrorAction SilentlyContinue
        if ($null -eq $process) {
            Write-Host ("[{0}] PID {1} 已停止，跳过。" -f $name, $pidValue)
            continue
        }
        if (-not (Test-PidMatchesService $name $process)) {
            Write-Host ("[{0}] PID {1} 命令行不匹配，跳过以避免误杀：{2}" -f $name, $pidValue, $process.Name) -ForegroundColor Yellow
            continue
        }
        $oldEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $null = & taskkill.exe /PID $pidValue /T /F 2>&1
        $ErrorActionPreference = $oldEap
        Write-Host ("[{0}] 已停止 PID {1}（{2}）" -f $name, $pidValue, $process.Name) -ForegroundColor Green
    }
}

Write-Host ''
Write-Host '=== 端口复查 ===' -ForegroundColor Cyan
for ($i = 0; $i -lt 20; $i++) {
    $still = @()
    foreach ($name in $Ports.Keys) {
        if (@(Get-ListenerPids $Ports[$name]).Count -gt 0) { $still += ("{0}:{1}" -f $name, $Ports[$name]) }
    }
    if ($still.Count -eq 0) { break }
    Start-Sleep -Milliseconds 500
}
foreach ($name in $Ports.Keys) {
    $listeners = @(Get-ListenerPids $Ports[$name])
    if ($listeners.Count -eq 0) {
        Write-Host ("[{0}] 端口 {1} 已释放" -f $name, $Ports[$name]) -ForegroundColor Green
    } else {
        Write-Host ("[{0}] 端口 {1} 仍被 PID {2} 占用" -f $name, $Ports[$name], ($listeners -join ',')) -ForegroundColor Red
    }
}

Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
Write-Host ("已清空 PID 记录：{0}" -f $PidFile)

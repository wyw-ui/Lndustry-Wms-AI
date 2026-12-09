# 一键启动全部服务：Ollama 11435 / Admin.NET 5005 / AI 8100 / 前端 8888。
# 进程通过 Start-Process -WindowStyle Hidden 脱离本 PowerShell 会话。
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AgentDir = $PSScriptRoot
$Root = Split-Path -Parent $AgentDir
$WebDir = Join-Path $Root 'Web'
$BackendDir = Join-Path $Root 'Admin.NET\Admin.NET.Web.Entry'
$BackendDll = Join-Path $BackendDir 'bin\Release\net10.0\Admin.NET.Web.Entry.dll'
$ContentRoot = Join-Path $BackendDir 'wwwroot'
$EnvFile = Join-Path $AgentDir '.env'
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
$LogFiles = @{
    ollama   = 'ollama-11435.log'
    backend  = 'backend-5005.log'
    ai       = 'uvicorn-8100.log'
    frontend = 'frontend-8888.log'
}

function Get-CommandPath([string]$Name) {
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $null }
    return [string]$cmd.Source
}

function Get-ListenerPids([int]$Port) {
    $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($conns.Count -eq 0) { return @() }
    return @($conns | ForEach-Object { [int]$_.OwningProcess } | Sort-Object -Unique)
}

function Get-DescendantPids([int]$ParentPid) {
    $found = @()
    $queue = New-Object System.Collections.Generic.Queue[int]
    $queue.Enqueue($ParentPid)
    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$current" -ErrorAction SilentlyContinue)
        foreach ($child in $children) {
            $childPid = [int]$child.ProcessId
            if ($found -notcontains $childPid -and $childPid -ne $ParentPid) {
                $found += $childPid
                $queue.Enqueue($childPid)
            }
        }
    }
    return $found
}

function Load-PidMap {
    $map = @{}
    if (-not (Test-Path $PidFile)) { return $map }
    try {
        $raw = Get-Content -Path $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $raw.PSObject.Properties) {
            $map[[string]$prop.Name] = @(
                $prop.Value |
                    ForEach-Object { [int]$_ } |
                    Where-Object { $null -ne (Get-Process -Id $_ -ErrorAction SilentlyContinue) }
            )
        }
    } catch {
        Write-Host "警告：无法读取 PID 记录 $PidFile，将重新记录。" -ForegroundColor Yellow
    }
    return $map
}

function Save-PidMap($Map) {
    $ordered = [ordered]@{}
    foreach ($name in $Services.Keys) {
        $ordered[$name] = @()
        if ($Map.ContainsKey($name)) { $ordered[$name] = @($Map[$name]) }
    }
    $ordered | ConvertTo-Json -Depth 4 | Set-Content -Path $PidFile -Encoding UTF8
}

function Add-Pids($Map, [string]$Name, $Pids) {
    $existing = @()
    if ($Map.ContainsKey($Name)) { $existing = @($Map[$Name]) }
    foreach ($item in $Pids) {
        $value = [int]$item
        if ($value -gt 0 -and $existing -notcontains $value) { $existing += $value }
    }
    $Map[$Name] = $existing
}

function Test-Http200([string]$Url) {
    $code = & curl.exe --noproxy '*' -s -o NUL -w '%{http_code}' $Url 2>$null
    return ([string]$code -eq '200')
}

# ---- LLM 后端位置判定：决定是否需要本地 Ollama ----
# 生产部署时 14B 可跑在客户机本地（如 127.0.0.1:11434）或独立服务器。
# 这里只依据 .env 的 LLM_* 配置判断，不写死任何 IP / 端口 / 模型名。
function Get-EnvValue([string]$Key) {
    if (-not (Test-Path -LiteralPath $EnvFile)) { return '' }
    foreach ($line in (Get-Content -LiteralPath $EnvFile)) {
        $trimmed = ([string]$line).Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
        $parts = $trimmed -split '=', 2
        if ($parts.Count -eq 2 -and $parts[0].Trim() -eq $Key) { return $parts[1].Trim() }
    }
    return ''
}

function Test-LlmNeedsLocalOllama {
    $backend = (Get-EnvValue 'LLM_BACKEND').ToLowerInvariant()
    # vLLM / OpenAI 兼容后端一律不需要本地 Ollama。
    if ($backend -in @('vllm', 'openai', 'openai-compatible')) { return $false }
    $llmUrl = Get-EnvValue 'LLM_BASE_URL'
    if ([string]::IsNullOrWhiteSpace($llmUrl)) {
        # 未配置 LLM_* 时走旧版 OLLAMA_BASE_URL，默认本地。
        return $true
    }
    # 远程地址（非 localhost / 127.0.0.1）不需要本地 Ollama。
    if ($llmUrl -match '://(127\.0\.0\.1|localhost|\[::1\])[:/]') { return $true }
    return $false
}

$needsLocalOllama = Test-LlmNeedsLocalOllama
if ($needsLocalOllama) {
    Write-Host 'LLM 后端模式：本地 Ollama（由本脚本管理 11435）' -ForegroundColor Cyan
} else {
    Write-Host 'LLM 后端模式：远程/Other（本脚本不启动本地 Ollama）' -ForegroundColor Cyan
}

function Wait-Health([string]$Name) {
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-Http200 $HealthUrls[$Name]) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Start-Detached([string]$Name) {
    # 通过 WMI Win32_Process.Create 启动：父进程是 WMI 提供程序宿主，
    # 不属于本 PowerShell 会话的进程树，会话结束后服务仍然存活。
    $launcher = Join-Path $AgentDir 'launch-service.ps1'
    $psExe = (Get-Command 'powershell.exe' -ErrorAction Stop).Source
    $command = '"' + $psExe + '" -NoProfile -ExecutionPolicy Bypass -File "' + $launcher + '" ' + $Name
    $wmi = [wmiclass]'Win32_Process'
    $result = $wmi.Create($command, $AgentDir, $null)
    if ($result.ReturnValue -ne 0) { throw "WMI 启动 $Name 失败，ReturnValue=$($result.ReturnValue)" }
    return [int]$result.ProcessId
}

Write-Host '=== 前置检查 ===' -ForegroundColor Cyan
$problems = @()
if (@(Get-ListenerPids 3306).Count -eq 0) { $problems += 'MySQL 3306 未监听' }
if (-not (Test-Path $EnvFile)) { $problems += "缺少 AI 配置文件 $EnvFile" }
if (-not (Test-Path $BackendDll)) { $problems += "缺少后端 DLL $BackendDll" }
if (-not (Test-Path $ContentRoot)) { $problems += "缺少后端 content-root $ContentRoot" }
$pythonPath = Get-CommandPath 'python'
if (-not $pythonPath) { $pythonPath = Get-CommandPath 'python3' }
if (-not $pythonPath) {
    $pythonRoot = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
    $candidates = @(Get-ChildItem -Path (Join-Path $pythonRoot '*\python.exe') -ErrorAction SilentlyContinue)
    if ($candidates.Count -gt 0) { $pythonPath = [string]$candidates[0].FullName }
}
$nodePath = Get-CommandPath 'node'
$dotnetPath = Get-CommandPath 'dotnet'
$npmPath = Get-CommandPath 'npm.cmd'
if (-not $npmPath) { $npmPath = Get-CommandPath 'npm' }
$ollamaPath = Get-CommandPath 'ollama'
$curlPath = Get-CommandPath 'curl.exe'
if (-not $pythonPath) { $problems += '未找到 python' }
if (-not $nodePath) { $problems += '未找到 node' }
if (-not $dotnetPath) { $problems += '未找到 dotnet' }
if (-not $npmPath) { $problems += '未找到 npm' }
if ($needsLocalOllama -and -not $ollamaPath) { $problems += '未找到 ollama（本地 LLM 模式必需；远程模式可忽略）' }
if (-not $curlPath) { $problems += '未找到 curl.exe' }
if ($problems.Count -gt 0) {
    foreach ($problem in $problems) { Write-Host "  [缺少] $problem" -ForegroundColor Red }
    exit 1
}
Write-Host '  前置检查通过' -ForegroundColor Green

$pidMap = Load-PidMap
$results = [ordered]@{}

foreach ($name in $Services.Keys) {
    # 远程 LLM 模式下跳过本地 Ollama：既不启动，也不因端口空闲而报警。
    if ($name -eq 'ollama' -and -not $needsLocalOllama) {
        $results[$name] = 'SKIP-REMOTE-LLM'
        Write-Host '[ollama] 远程 LLM 模式，跳过本地 Ollama' -ForegroundColor DarkGray
        continue
    }
    $port = $Services[$name]
    $listeners = @(Get-ListenerPids $port)
    if ($listeners.Count -gt 0) {
        $all = @($listeners)
        foreach ($rootPid in $listeners) { $all += @(Get-DescendantPids $rootPid) }
        Add-Pids $pidMap $name $all
        $results[$name] = 'SKIP'
        Write-Host ("[{0}] 端口 {1} 已运行（PID {2}），跳过启动，已纳入 PID 记录" -f $name, $port, ($listeners -join ',')) -ForegroundColor Yellow
        continue
    }

    try {
        $launcherPid = Start-Detached $name
        Add-Pids $pidMap $name @($launcherPid)
        $results[$name] = 'STARTED'
        Write-Host ("[{0}] 已通过 WMI 脱离会话启动，启动器 PID {1}" -f $name, $launcherPid) -ForegroundColor Green
    } catch {
        $results[$name] = 'FAIL'
        Write-Host ("[{0}] 启动失败：{1}" -f $name, $_.Exception.Message) -ForegroundColor Red
    }
}

Save-PidMap $pidMap

Write-Host ''
Write-Host '=== 健康检查 ===' -ForegroundColor Cyan
$summary = @()
foreach ($name in $Services.Keys) {
    if ($name -eq 'ollama' -and -not $needsLocalOllama) {
        $summary += [pscustomobject]@{ 服务 = $name; 端口 = $Services[$name]; 状态 = 'SKIP'; PID = '-'; 日志 = '-' }
        continue
    }
    $ok = Wait-Health $name
    # 子进程（尤其是 npm -> node/vite）在启动后补充进 PID 记录。
    $roots = @()
    if ($pidMap.ContainsKey($name)) { $roots = @($pidMap[$name]) }
    $roots += @(Get-ListenerPids $Services[$name])
    foreach ($rootPid in $roots) { Add-Pids $pidMap $name @(Get-DescendantPids $rootPid) }
    Save-PidMap $pidMap
    $recorded = @()
    if ($pidMap.ContainsKey($name)) { $recorded = @($pidMap[$name]) }
    if ($ok) {
        Write-Host ("[{0}] OK  PID={1}" -f $name, ($recorded -join ',')) -ForegroundColor Green
        $summary += [pscustomobject]@{ 服务 = $name; 端口 = $Services[$name]; 状态 = 'OK'; PID = ($recorded -join ','); 日志 = $LogFiles[$name] }
    } else {
        Write-Host ("[{0}] 失败，请查看日志：{1}" -f $name, (Join-Path $AgentDir $LogFiles[$name])) -ForegroundColor Red
        $summary += [pscustomobject]@{ 服务 = $name; 端口 = $Services[$name]; 状态 = 'FAIL'; PID = ($recorded -join ','); 日志 = $LogFiles[$name] }
    }
}
Save-PidMap $pidMap

Write-Host ''
$summary | Format-Table -AutoSize
Write-Host ("PID 记录文件：{0}" -f $PidFile)
if (@($summary | Where-Object { $_.状态 -notin @('OK', 'SKIP') }).Count -gt 0) { exit 2 }
Write-Host '全部服务就绪。' -ForegroundColor Green

# WMS-AI 全栈一键启动：数据库自动导入 -> 后端 -> AI -> 前端 -> 健康检查
param(
    [switch]$ResetDatabase,
    [switch]$ConfirmReset,
    [switch]$SkipDatabase
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$Services = [ordered]@{
    ollama   = 11435
    backend  = 5005
    ai       = 8100
    frontend = 8888
}

function Get-EnvValue([string]$Key) {
    $envFile = Join-Path $PackageRoot 'wms-ai-agent\.env'
    if (-not (Test-Path -LiteralPath $envFile)) { return '' }
    foreach ($line in (Get-Content -LiteralPath $envFile -Encoding UTF8)) {
        $t = ([string]$line).Trim()
        if (-not $t -or $t.StartsWith('#')) { continue }
        $parts = $t -split '=', 2
        if ($parts.Count -eq 2 -and $parts[0].Trim() -eq $Key) { return $parts[1].Trim() }
    }
    return ''
}

function Test-LlmNeedsLocalOllama {
    $backendName = (Get-EnvValue 'LLM_BACKEND').ToLowerInvariant()
    if ($backendName -in @('vllm', 'openai', 'openai-compatible')) { return $false }
    $llmUrl = Get-EnvValue 'LLM_BASE_URL'
    if ([string]::IsNullOrWhiteSpace($llmUrl)) { return $true }
    if ($llmUrl -match '://(127\.0\.0\.1|localhost|\[::1\])[:/]') { return $true }
    return $false
}
$needsLocalOllama = Test-LlmNeedsLocalOllama

Write-Host '========================================================' -ForegroundColor Cyan
Write-Host '  WMS-AI 全栈一键启动（前端 + 后端 + 数据库 + AI）' -ForegroundColor Cyan
Write-Host "  包路径：$PackageRoot" -ForegroundColor Cyan
Write-Host '========================================================' -ForegroundColor Cyan

Write-Step '前置检查（运行时与工具）...'
$problems = @()
if (-not (Get-MysqlTool 'mysql.exe')) { $problems += '未找到 mysql.exe（MySQL 8.4 客户端）' }
if (-not (Get-ToolPath 'dotnet')) { $problems += '未找到 dotnet（.NET 10）' }
if (-not (Get-ToolPath 'node')) { $problems += '未找到 node' }
if (-not (Get-ToolPath 'npm.cmd') -and -not (Get-ToolPath 'npm')) { $problems += '未找到 npm' }
if (-not (Get-PythonPath)) { $problems += '未找到 python' }
if (-not (Get-ToolPath 'curl.exe')) { $problems += '未找到 curl.exe' }
if ($needsLocalOllama -and -not (Get-OllamaPath)) { $problems += '未找到 ollama（本地 LLM 模式必需；远程 LLM 可忽略）' }
if (-not (Test-Path -LiteralPath (Join-Path $PackageRoot 'Admin.NET\Admin.NET.Web.Entry\bin\Release\net10.0\Admin.NET.Web.Entry.dll'))) {
    $problems += '缺少后端编译产物 Admin.NET\Admin.NET.Web.Entry\bin\Release\net10.0\Admin.NET.Web.Entry.dll'
}
if (-not (Test-Path -LiteralPath (Join-Path $PackageRoot 'wms-ai-agent\.env'))) {
    $problems += '缺少 AI 配置 wms-ai-agent\.env'
}
if (-not (Test-Path -LiteralPath (Join-Path $PackageRoot 'Web\node_modules'))) {
    $problems += '缺少前端依赖 Web\node_modules（请运行 pnpm install 或使用完整发布包）'
}
if ($problems.Count -gt 0) {
    foreach ($p in $problems) { Write-Fail $p }
    exit 1
}
$llmMode = if ($needsLocalOllama) { '本地 Ollama 11435' } else { '远程/Other' }
Write-Ok "前置检查通过（LLM 模式：$llmMode）"

if (-not $SkipDatabase) {
    Write-Step '步骤 1/3：确保 MySQL 并自动导入数据库基线...'
    $dbArgs = @()
    if ($ResetDatabase) { $dbArgs += '-Reset' }
    if ($ConfirmReset) { $dbArgs += '-ConfirmReset' }
    $importScript = Join-Path $PSScriptRoot 'import-database.ps1'
    & $importScript @dbArgs
    if ($LASTEXITCODE -ne 0) { Write-Fail '数据库导入失败，终止启动'; exit 1 }
} else {
    Write-Warn '已指定 -SkipDatabase，跳过数据库导入'
}

Write-Step '步骤 2/3：启动应用服务...'
$pidMap = Load-PidMap
$results = [ordered]@{}
$launcher = Join-Path $PSScriptRoot 'launch-service.ps1'
$psExe = (Get-Command 'powershell.exe' -ErrorAction Stop).Source

foreach ($name in $Services.Keys) {
    if ($name -eq 'ollama' -and -not $needsLocalOllama) {
        $results[$name] = 'SKIP-REMOTE-LLM'
        Write-Host " [ollama] 远程 LLM 模式，跳过本地 Ollama" -ForegroundColor DarkGray
        continue
    }
    $port = [int]$Services[$name]
    $listeners = @(Get-ListenerPids $port)
    if ($listeners.Count -gt 0) {
        $all = @($listeners)
        foreach ($rootPid in $listeners) { $all += @(Get-DescendantPids $rootPid) }
        Add-Pids $pidMap $name $all
        $results[$name] = 'SKIP'
        Write-Host " [$name] 端口 $port 已运行（PID $($listeners -join ',')），跳过启动并纳入 PID 记录" -ForegroundColor Yellow
        continue
    }
    try {
        $command = '"' + $psExe + '" -NoProfile -ExecutionPolicy Bypass -File "' + $launcher + '" ' + $name
        $wmi = [wmiclass]'Win32_Process'
        $r = $wmi.Create($command, $PackageRoot, $null)
        if ($r.ReturnValue -ne 0) { throw "WMI ReturnValue=$($r.ReturnValue)" }
        Add-Pids $pidMap $name @([int]$r.ProcessId)
        $results[$name] = 'STARTED'
        Write-Ok "[$name] 已脱离会话启动（启动器 PID $($r.ProcessId)）"
    } catch {
        $results[$name] = 'FAIL'
        Write-Fail "[$name] 启动失败：$($_.Exception.Message)"
    }
}
Save-PidMap $pidMap

Write-Step '步骤 3/3：服务健康检查...'
$summary = @()
foreach ($name in $Services.Keys) {
    if ($name -eq 'ollama' -and -not $needsLocalOllama) {
        $summary += [pscustomobject]@{ 服务 = $name; 端口 = $Services[$name]; 状态 = 'SKIP'; 日志 = '-' }
        continue
    }
    $url = [string]$Deploy.services.PSObject.Properties[$name].Value.health
    $ok = Wait-Health $url 60
    $roots = @()
    if ($pidMap.ContainsKey($name)) { $roots = @($pidMap[$name]) }
    $roots += @(Get-ListenerPids ([int]$Services[$name]))
    foreach ($rootPid in $roots) { Add-Pids $pidMap $name @(Get-DescendantPids $rootPid) }
    $recorded = @($pidMap[$name])
    if ($ok) {
        Write-Ok "[$name] OK  PID=$($recorded -join ',')"
    } else {
        Write-Fail "[$name] 健康检查失败，请查看日志：$LogDir\$name.log / $name.err.log"
    }
    $summary += [pscustomobject]@{ 服务 = $name; 端口 = $Services[$name]; 状态 = $(if ($ok) { 'OK' } else { 'FAIL' }); 日志 = "$name.log" }
}
Save-PidMap $pidMap
Write-Host ''
$summary | Format-Table -AutoSize
Write-Host '--- 访问入口 ---' -ForegroundColor Cyan
Write-Host '  前端界面：      http://127.0.0.1:8888' -ForegroundColor Green
Write-Host '  后端接口/Swagger：http://127.0.0.1:5005/index.html' -ForegroundColor Green
Write-Host '  AI Agent 文档： http://127.0.0.1:8100/docs' -ForegroundColor Green
Write-Host '  默认账号：      superAdmin.NET / 123456（见 Web/.env.development）' -ForegroundColor Green
Write-Host "  PID 记录：      $PidFile" -ForegroundColor DarkGray
Write-Host "  日志目录：      $LogDir" -ForegroundColor DarkGray

if (@($summary | Where-Object { $_.状态 -notin @('OK', 'SKIP') }).Count -gt 0) {
    Write-Fail '部分服务未就绪，请按上表日志排查'
    exit 2
}
Write-Host 'ALL_SERVICES_READY: 数据库 + 后端 + AI + 前端全部就绪' -ForegroundColor Green
exit 0

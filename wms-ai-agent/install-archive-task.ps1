# 审计归档 watchdog 的 WMI 安装/卸载脚本（Windows，脱离会话常驻）。
# 安装：powershell -NoProfile -ExecutionPolicy Bypass -File install-archive-task.ps1
# 卸载：powershell -NoProfile -ExecutionPolicy Bypass -File install-archive-task.ps1 -Uninstall
# 说明：本脚本只写 PID 记录，不修改 start-all/stop-all/status-all 与一键启动器。
param(
    [switch]$Uninstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AgentDir = $PSScriptRoot
$Watchdog = Join-Path $AgentDir 'scripts\archive_watchdog.py'
$EnvFile = Join-Path $AgentDir '.env'
$PidFile = Join-Path $AgentDir '.archive-watchdog.pid'
$LogFile = Join-Path $AgentDir '.archive-watchdog.log'
$RequiredEnv = @('DB_HOST', 'DB_PORT', 'DB_ROOT_USER', 'DB_ROOT_PASSWORD', 'DB_NAME')

function Read-DotEnv([string]$Path) {
    $values = @{}
    foreach ($raw in (Get-Content -Path $Path -Encoding UTF8)) {
        $line = [string]$raw
        if ([string]::IsNullOrWhiteSpace($line) -or $line.Trim().StartsWith('#')) { continue }
        $idx = $line.IndexOf('=')
        if ($idx -lt 0) { continue }
        $key = $line.Substring(0, $idx).Trim()
        if ([string]::IsNullOrWhiteSpace($key)) { continue }
        $values[$key] = $line.Substring($idx + 1).Trim()
    }
    return $values
}

function Get-WatchdogPid {
    if (-not (Test-Path $PidFile)) { return $null }
    $raw = (Get-Content -Path $PidFile -Raw -Encoding UTF8).Trim()
    $parsed = 0
    if (-not [int]::TryParse($raw, [ref]$parsed)) { return $null }
    return $parsed
}

function Test-WatchdogProcess($Process) {
    if ($null -eq $Process) { return $false }
    $cmd = [string]$Process.CommandLine
    return ($cmd -like '*archive_watchdog.py*')
}

function Get-CommandPath([string]$CommandName) {
    $cmd = Get-Command $CommandName -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $null }
    return [string]$cmd.Source
}

function Quote-Path([string]$Value) {
    return "'" + $Value.Replace("'", "''") + "'"
}

function Stop-WatchdogTree([int]$ProcessId) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
    if ($null -eq $proc -or -not (Test-WatchdogProcess $proc)) {
        Write-Host ("[watchdog] PID {0} 不存在或命令行不匹配，跳过以避免误杀。" -f $ProcessId) -ForegroundColor Yellow
        return $false
    }
    # 先停 python 子进程，再停 powershell 包装进程（命令行均需匹配 watchdog 特征）。
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$ProcessId" -ErrorAction SilentlyContinue |
        Where-Object { Test-WatchdogProcess $_ })
    $targets = @($children) + @($proc)
    foreach ($target in ($targets | Sort-Object ProcessId -Descending)) {
        $oldEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $null = & taskkill.exe /PID ([int]$target.ProcessId) /T /F 2>&1
        $ErrorActionPreference = $oldEap
        Write-Host ("[watchdog] 已停止 PID {0}（{1}）" -f $target.ProcessId, $target.Name) -ForegroundColor Green
    }
    return $true
}

if ($Uninstall) {
    $watchdogPid = Get-WatchdogPid
    if ($null -eq $watchdogPid) {
        Write-Host '没有 .archive-watchdog.pid 记录，无需卸载。' -ForegroundColor Yellow
        exit 0
    }
    $null = Stop-WatchdogTree $watchdogPid
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host ("已清空 PID 记录：{0}" -f $PidFile)
    exit 0
}

# ---- 安装前置检查 ----
foreach ($required in @($Watchdog, $EnvFile)) {
    if (-not (Test-Path $required)) { throw "缺少必需文件：$required" }
}
$envValues = Read-DotEnv $EnvFile
foreach ($key in $RequiredEnv) {
    if (-not $envValues.ContainsKey($key) -or [string]::IsNullOrWhiteSpace($envValues[$key])) {
        throw ".env 缺少必需配置项：$key（请在 .env 中补齐后重试）"
    }
}
Write-Host ('已从 .env 校验：' + ($RequiredEnv -join ', ') + '（密码不回显）') -ForegroundColor Green
Write-Host '说明：WMI 创建的进程不继承本会话环境，watchdog 启动时由 app.config.load_dotenv() 读取同样的 .env。' -ForegroundColor DarkGray

# 幂等：已安装且进程命令行仍匹配则不重复启动。
$existingPid = Get-WatchdogPid
if ($null -ne $existingPid) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$existingPid" -ErrorAction SilentlyContinue
    if (Test-WatchdogProcess $proc) {
        Write-Host ("watchdog 已在运行，PID={0}；未重复安装。" -f $existingPid) -ForegroundColor Yellow
        exit 0
    }
    Write-Host ("PID {0} 记录已失效，清理后重新安装。" -f $existingPid) -ForegroundColor Yellow
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
}

$pythonPath = Get-CommandPath 'python'
if (-not $pythonPath) { $pythonPath = Get-CommandPath 'python3' }
if (-not $pythonPath) {
    $pythonRoot = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
    $candidates = @(Get-ChildItem -Path (Join-Path $pythonRoot '*\python.exe') -ErrorAction SilentlyContinue)
    if ($candidates.Count -gt 0) { $pythonPath = [string]$candidates[0].FullName }
}
if (-not $pythonPath) { throw '未找到 python，请先安装或将其加入 PATH。' }
$psExe = (Get-Command 'powershell.exe' -ErrorAction Stop).Source

# WMI 无法直接传工作目录环境变量：用 powershell -Command 包一层，设置工作目录为 wms-ai-agent，
# stdout/stderr 全部追加到同一个 watchdog 日志；watchdog 内部再读 .env。
$inner = '& ' + (Quote-Path $pythonPath) + ' ' + (Quote-Path $Watchdog) +
    ' --log ' + (Quote-Path $LogFile) + ' *>> ' + (Quote-Path $LogFile)
$command = '"' + $psExe + '" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "' + $inner + '"'

$wmi = [wmiclass]'Win32_Process'
$result = $wmi.Create($command, $AgentDir, $null)
if ($result.ReturnValue -ne 0 -or [int]$result.ProcessId -le 0) {
    throw ("WMI 启动 watchdog 失败，ReturnValue={0}" -f $result.ReturnValue)
}
$watchdogPid = [int]$result.ProcessId
[System.IO.File]::WriteAllText($PidFile, [string]$watchdogPid, [System.Text.UTF8Encoding]::new($false))

Write-Host ("已通过 WMI 脱离会话启动归档 watchdog，PID={0}" -f $watchdogPid) -ForegroundColor Green
Write-Host ("PID 记录：{0}" -f $PidFile)
Write-Host ("日志：{0}" -f $LogFile)
Write-Host '调度：每周日 02:00（本地时间）；归档前检查 24h 内备份，缺失/过期则跳过并告警。'

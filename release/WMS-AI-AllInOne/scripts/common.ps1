# 公共函数库：配置、日志、工具定位、MySQL 临时凭据、端口与健康检查
$ErrorActionPreference = 'Stop'

# 独立发布包默认以包根为应用根；开发目录可通过 WMS_PACKAGE_ROOT 覆盖，复用同一套脚本
if ($env:WMS_PACKAGE_ROOT -and (Test-Path -LiteralPath $env:WMS_PACKAGE_ROOT)) {
    $PackageRoot = [System.IO.Path]::GetFullPath($env:WMS_PACKAGE_ROOT)
} else {
    $PackageRoot = Split-Path -Parent $PSScriptRoot
}
$ConfigPath = Join-Path $PSScriptRoot '..\config\deploy.json'
$DatabaseDir = Join-Path $PSScriptRoot '..\database'
$LogDir = Join-Path $PackageRoot 'logs'
$PidFile = Join-Path $PackageRoot '.allinone.pids'

if (-not (Test-Path -LiteralPath $ConfigPath)) { throw "缺少配置文件：$ConfigPath" }
$Deploy = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not (Test-Path -LiteralPath $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }

function Write-Step([string]$Msg) { Write-Host "==> $Msg" -ForegroundColor Cyan }
function Write-Ok([string]$Msg)   { Write-Host " [OK] $Msg" -ForegroundColor Green }
function Write-Warn([string]$Msg) { Write-Host " [WARN] $Msg" -ForegroundColor Yellow }
function Write-Fail([string]$Msg) { Write-Host " [FAIL] $Msg" -ForegroundColor Red }

function Get-ToolPath([string]$Name) {
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($null -ne $cmd -and $cmd.Source) { return [string]$cmd.Source }
    return $null
}

function Get-MysqlTool([string]$ExeName) {
    $path = Get-ToolPath $ExeName
    if ($path) { return $path }
    $roots = @('C:\Program Files\MySQL', 'C:\Program Files (x86)\MySQL')
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $found = Get-ChildItem -Path (Join-Path $root ('MySQL Server *\bin\' + $ExeName)) -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return [string]$found.FullName }
    }
    return $null
}

function Get-PythonPath {
    $path = Get-ToolPath 'python'
    if (-not $path) { $path = Get-ToolPath 'python3' }
    if (-not $path) {
        $versions = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
        $found = Get-ChildItem -Path (Join-Path $versions '*\python.exe') -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return [string]$found.FullName }
    }
    return $path
}

function Get-OllamaPath {
    $path = Get-ToolPath 'ollama'
    if (-not $path) {
        $fallback = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (Test-Path -LiteralPath $fallback) { return $fallback }
    }
    return $path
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

function Test-Http200([string]$Url) {
    try {
        $code = & curl.exe --noproxy '*' -s -o NUL -w '%{http_code}' $Url 2>$null
        return ([string]$code -eq '200')
    } catch { return $false }
}

function Wait-Health([string]$Url, [int]$TimeoutSec = 60) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-Http200 $Url) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function New-MysqlDefaultsFile {
    param([string]$User, [string]$Password, [string]$HostName, [int]$Port)
    $tmp = [System.IO.Path]::GetTempFileName()
    $content = "[client]`r`nhost=$HostName`r`nport=$Port`r`nuser=$User`r`npassword=$Password`r`n"
    [System.IO.File]::WriteAllText($tmp, $content, (New-Object System.Text.UTF8Encoding($false)))
    return $tmp
}

function Invoke-Mysql {
    param([string]$DefaultsFile, [string]$Sql, [string]$Database = '')
    $mysql = Get-MysqlTool 'mysql.exe'
    if (-not $mysql) { throw '未找到 mysql.exe，请先安装 MySQL 8.4 客户端' }
    $mysqlArgs = @("--defaults-extra-file=$DefaultsFile", '-N', '-B')
    if ($Database) { $mysqlArgs += $Database }
    $mysqlArgs += @('-e', $Sql)
    $out = & $mysql @mysqlArgs 2>&1
    if ($LASTEXITCODE -ne 0) { throw "MySQL 执行失败：$($out -join ' ')" }
    return @($out | ForEach-Object { [string]$_ } | Where-Object { $_.Trim() -ne '' })
}

function Invoke-MysqlFile {
    param([string]$DefaultsFile, [string]$SqlFile, [string]$Database = '')
    $mysql = Get-MysqlTool 'mysql.exe'
    if (-not $mysql) { throw '未找到 mysql.exe，请先安装 MySQL 8.4 客户端' }
    # 直接以 UTF-8 字节流喂给 mysql stdin，规避 Windows 中文路径与控制台编码问题
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $mysql
    $psi.Arguments = "--defaults-extra-file=$DefaultsFile --default-character-set=utf8mb4"
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $proc = [System.Diagnostics.Process]::Start($psi)
    if ($Database) {
        if ($Database -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { throw "非法库名：$Database" }
        $prefix = [System.Text.Encoding]::UTF8.GetBytes("USE ``$Database``;`n")
        $proc.StandardInput.BaseStream.Write($prefix, 0, $prefix.Length)
    }
    $bytes = [System.IO.File]::ReadAllBytes($SqlFile)
    $proc.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
    $proc.StandardInput.Close()
    $stdout = $proc.StandardOutput.ReadToEnd()
    $stderr = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    if ($proc.ExitCode -ne 0) {
        throw "导入 $SqlFile 失败（exit=$($proc.ExitCode)）：$($stderr.Trim())"
    }
}

function Load-PidMap {
    $map = @{}
    if (-not (Test-Path -LiteralPath $PidFile)) { return $map }
    try {
        $raw = Get-Content -LiteralPath $PidFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $raw.PSObject.Properties) {
            $map[[string]$prop.Name] = @($prop.Value | ForEach-Object { [int]$_ } |
                Where-Object { $null -ne (Get-Process -Id $_ -ErrorAction SilentlyContinue) })
        }
    } catch { Write-Warn "PID 记录损坏，已忽略：$PidFile" }
    return $map
}

function Save-PidMap($Map) {
    $ordered = [ordered]@{}
    foreach ($name in @('mysql', 'backend', 'ai', 'frontend', 'ollama')) {
        $ordered[$name] = @()
        if ($Map.ContainsKey($name)) { $ordered[$name] = @($Map[$name]) }
    }
    $ordered | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $PidFile -Encoding UTF8
}

function Add-Pids($Map, [string]$Name, $Pids) {
    $existing = @()
    if ($Map.ContainsKey($Name)) { $existing = @($Map[$Name]) }
    foreach ($item in $Pids) {
        $v = [int]$item
        if ($v -gt 0 -and $existing -notcontains $v) { $existing += $v }
    }
    $Map[$Name] = $existing
}

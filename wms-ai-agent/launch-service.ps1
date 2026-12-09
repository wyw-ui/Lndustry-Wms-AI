# 由计划任务调用的单个服务启动器：在当前任务会话内前台等待服务进程。
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File launch-service.ps1 <ollama|backend|ai|frontend>
param(
    [Parameter(Mandatory = $true)]
    [string]$Name
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AgentDir = $PSScriptRoot
$Root = Split-Path -Parent $AgentDir
$WebDir = Join-Path $Root 'Web'
$BackendDir = Join-Path $Root 'Admin.NET\Admin.NET.Web.Entry'
$BackendDll = Join-Path $BackendDir 'bin\Release\net10.0\Admin.NET.Web.Entry.dll'
$ContentRoot = Join-Path $BackendDir 'wwwroot'

$LogFiles = @{
    ollama   = 'ollama-11435.log'
    backend  = 'backend-5005.log'
    ai       = 'uvicorn-8100.log'
    frontend = 'frontend-8888.log'
}

function Get-CommandPath([string]$CommandName) {
    $cmd = Get-Command $CommandName -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $null }
    return [string]$cmd.Source
}

function Remove-DuplicateEnvVars {
    $removed = @{}
    $seen = @{}
    $vars = [Environment]::GetEnvironmentVariables()
    foreach ($key in $vars.Keys) {
        $lower = ([string]$key).ToLowerInvariant()
        if ($seen.ContainsKey($lower)) {
            $removed[[string]$key] = [string]$vars[$key]
            Remove-Item -Path ("Env:" + [string]$key) -ErrorAction SilentlyContinue
        } else {
            $seen[$lower] = [string]$key
        }
    }
    return $removed
}

function Restore-EnvVars($Removed) {
    foreach ($key in $Removed.Keys) {
        [Environment]::SetEnvironmentVariable([string]$key, [string]$Removed[$key])
    }
}

$pythonPath = Get-CommandPath 'python'
if (-not $pythonPath) { $pythonPath = Get-CommandPath 'python3' }
if (-not $pythonPath) {
    $pythonRoot = Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions'
    $candidates = @(Get-ChildItem -Path (Join-Path $pythonRoot '*\python.exe') -ErrorAction SilentlyContinue)
    if ($candidates.Count -gt 0) { $pythonPath = [string]$candidates[0].FullName }
}
$dotnetPath = Get-CommandPath 'dotnet'
$npmPath = Get-CommandPath 'npm.cmd'
if (-not $npmPath) { $npmPath = Get-CommandPath 'npm' }
$ollamaPath = Get-CommandPath 'ollama'
if (-not $ollamaPath) { $ollamaPath = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe' }

$outLog = Join-Path $AgentDir $LogFiles[$Name]
$errLog = Join-Path $AgentDir (($LogFiles[$Name] -replace '\.log$', '') + '.err.log')

$duplicates = Remove-DuplicateEnvVars
try {
    switch ($Name) {
        'ollama' {
            $env:CUDA_VISIBLE_DEVICES = '-1'
            $env:OLLAMA_HOST = '127.0.0.1:11435'
            $arguments = @('serve')
            $filePath = $ollamaPath
            $workDir = $AgentDir
        }
        'backend' {
            $arguments = @('"' + $BackendDll + '"', '--content-root', '"' + $ContentRoot + '"')
            $filePath = $dotnetPath
            $workDir = $BackendDir
        }
        'ai' {
            $arguments = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8100')
            # AI_WORKERS：优先进程环境变量，其次 .env；默认 1（保持原行为），>1 才传 --workers。
            $workersValue = [Environment]::GetEnvironmentVariable('AI_WORKERS')
            $envFile = Join-Path $AgentDir '.env'
            if ([string]::IsNullOrWhiteSpace($workersValue) -and (Test-Path -LiteralPath $envFile)) {
                foreach ($line in (Get-Content -LiteralPath $envFile)) {
                    $trimmed = ([string]$line).Trim()
                    if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
                    $parts = $trimmed -split '=', 2
                    if ($parts.Count -eq 2 -and $parts[0].Trim() -eq 'AI_WORKERS') {
                        $workersValue = $parts[1].Trim().Trim([char]34, [char]39)
                        break
                    }
                }
            }
            $workers = 0
            if (-not [string]::IsNullOrWhiteSpace($workersValue)) {
                [void][int]::TryParse($workersValue, [ref]$workers)
            }
            if ($workers -gt 1) {
                $arguments += @('--workers', [string]$workers)
            }
            $filePath = $pythonPath
            $workDir = $AgentDir
        }
        'frontend' {
            $arguments = @('run', 'dev')
            $filePath = $npmPath
            $workDir = $WebDir
        }
        default { throw "未知服务: $Name" }
    }
    Start-Process -FilePath $filePath -ArgumentList $arguments -WorkingDirectory $workDir `
        -RedirectStandardOutput $outLog -RedirectStandardError $errLog `
        -WindowStyle Hidden -Wait
} finally {
    Restore-EnvVars $duplicates
}

# 独立服务启动器：以包内相对路径启动单个服务，日志写入包内 logs\
param([Parameter(Mandatory = $true)][string]$Name)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$BackendDll = Join-Path $PackageRoot 'Admin.NET\Admin.NET.Web.Entry\bin\Release\net10.0\Admin.NET.Web.Entry.dll'
$ContentRoot = Join-Path $PackageRoot 'Admin.NET\Admin.NET.Web.Entry\wwwroot'
$WebDir = Join-Path $PackageRoot 'Web'
$AgentDir = Join-Path $PackageRoot 'wms-ai-agent'

function Remove-DuplicateEnvVars {
    $removed = @{}
    $seen = @{}
    foreach ($key in [Environment]::GetEnvironmentVariables().Keys) {
        $lower = ([string]$key).ToLowerInvariant()
        if ($seen.ContainsKey($lower)) {
            $removed[[string]$key] = [string][Environment]::GetEnvironmentVariables()[$key]
            Remove-Item -Path ("Env:" + [string]$key) -ErrorAction SilentlyContinue
        } else { $seen[$lower] = [string]$key }
    }
    return $removed
}
function Restore-EnvVars($Removed) {
    foreach ($key in $Removed.Keys) {
        [Environment]::SetEnvironmentVariable([string]$key, [string]$Removed[$key])
    }
}

$outLog = Join-Path $LogDir "$Name.log"
$errLog = Join-Path $LogDir "$Name.err.log"
$duplicates = Remove-DuplicateEnvVars
try {
    switch ($Name) {
        'backend' {
            if (-not (Test-Path -LiteralPath $BackendDll)) { throw "缺少后端 DLL：$BackendDll" }
            $filePath = Get-ToolPath 'dotnet'
            if (-not $filePath) { throw '未找到 dotnet' }
            $arguments = @('"' + $BackendDll + '"', '--content-root', '"' + $ContentRoot + '"')
            $workDir = Split-Path -Parent $BackendDll
        }
        'ai' {
            $filePath = Get-PythonPath
            if (-not $filePath) { throw '未找到 python' }
            $envFile = Join-Path $AgentDir '.env'
            $workers = 1
            if (Test-Path -LiteralPath $envFile) {
                foreach ($line in (Get-Content -LiteralPath $envFile -Encoding UTF8)) {
                    $t = ([string]$line).Trim()
                    if ($t -and -not $t.StartsWith('#') -and $t -match '^AI_WORKERS\s*=\s*(.+)$') {
                        $w = 0
                        if ([int]::TryParse($Matches[1].Trim().Trim([char]34, [char]39), [ref]$w) -and $w -gt 1) {
                            Write-Warn "AI_WORKERS=$w 会导致多轮上下文丢失，已强制为 1"
                        }
                    }
                }
            }
            $arguments = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8100')
            $workDir = $AgentDir
        }
        'frontend' {
            $filePath = Get-ToolPath 'npm.cmd'
            if (-not $filePath) { $filePath = Get-ToolPath 'npm' }
            if (-not $filePath) { throw '未找到 npm' }
            $arguments = @('run', 'dev')
            $workDir = $WebDir
        }
        'ollama' {
            $filePath = Get-OllamaPath
            if (-not $filePath) { throw '未找到 ollama' }
            $env:CUDA_VISIBLE_DEVICES = '-1'
            $env:OLLAMA_HOST = '127.0.0.1:11435'
            $arguments = @('serve')
            $workDir = $AgentDir
        }
        default { throw "未知服务：$Name" }
    }
    Start-Process -FilePath $filePath -ArgumentList $arguments -WorkingDirectory $workDir `
        -RedirectStandardOutput $outLog -RedirectStandardError $errLog `
        -WindowStyle Hidden -Wait
} finally {
    Restore-EnvVars $duplicates
}

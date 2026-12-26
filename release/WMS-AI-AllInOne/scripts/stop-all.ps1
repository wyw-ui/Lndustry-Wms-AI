# 停止本发布包启动的服务（仅杀 PID 记录内的进程及其后代，不误伤其他程序）
param([switch]$StopDatabase)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$map = Load-PidMap
$targets = @()
foreach ($name in @('ollama', 'frontend', 'ai', 'backend')) {
    if ($map.ContainsKey($name)) { $targets += @($map[$name]) }
}
$targets = @($targets | Sort-Object -Unique)

if ($targets.Count -eq 0) {
    Write-Warn 'PID 记录中没有运行中的本包服务'
} else {
    Write-Step "停止 $($targets.Count) 个进程（本包启动器及其子进程）..."
    foreach ($pidItem in $targets) {
        $proc = Get-Process -Id $pidItem -ErrorAction SilentlyContinue
        if ($null -eq $proc) { continue }
        try {
            Stop-Process -Id $pidItem -Force -ErrorAction Stop
            Write-Ok "已停止 PID=$pidItem ($($proc.ProcessName))"
        } catch {
            Write-Warn "停止 PID=$pidItem 失败：$($_.Exception.Message)"
        }
    }
}
$empty = @{}
Save-PidMap $empty

if ($StopDatabase) {
    $container = [string]$Deploy.database.docker_container
    $docker = Get-ToolPath 'docker'
    if ($docker) {
        $running = & $docker ps --filter "name=^/$container$" --format '{{.Names}}' 2>$null
        if ($running -eq $container) {
            & $docker stop $container | Out-Null
            Write-Ok "已停止 Docker 数据库容器 $container"
        }
    }
    Write-Warn '本机 Windows MySQL 服务未停止（避免影响其他系统）；如需停止请手动执行 Stop-Service MySQL84'
}

Write-Host 'STOP_ALL: 完成' -ForegroundColor Green

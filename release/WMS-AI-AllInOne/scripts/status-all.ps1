# 全栈状态检查
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$rows = @()
foreach ($prop in $Deploy.services.PSObject.Properties) {
    $name = $prop.Name
    $port = [int]$prop.Value.port
    $url = [string]$prop.Value.health
    $pids = @(Get-ListenerPids $port)
    $health = if (Test-Http200 $url) { 'OK' } elseif ($pids.Count -gt 0) { 'LISTEN-UNHEALTHY' } else { 'DOWN' }
    $rows += [pscustomobject]@{
        服务 = $name
        端口 = $port
        监听PID = $(if ($pids.Count -gt 0) { $pids -join ',' } else { '-' })
        健康 = $health
    }
}
$dbPort = [int]$Deploy.database.port
$dbPids = @(Get-ListenerPids $dbPort)
$rows += [pscustomobject]@{
    服务 = 'mysql'
    端口 = $dbPort
    监听PID = $(if ($dbPids.Count -gt 0) { $dbPids -join ',' } else { '-' })
    健康 = $(if ($dbPids.Count -gt 0) { 'LISTEN' } else { 'DOWN' })
}
$rows | Format-Table -AutoSize
if (@($rows | Where-Object { $_.服务 -ne 'mysql' -and $_.健康 -ne 'OK' }).Count -gt 0) {
    Write-Warn '存在未就绪服务，请执行一键启动.bat 或查看 logs\ 目录'
    exit 1
}
Write-Ok '全部应用服务健康'
exit 0

# 确保 MySQL 可用：复用本机 3306 -> 启动 Windows MySQL 服务 -> Docker mysql:8.4
. (Join-Path $PSScriptRoot 'common.ps1')

function Ensure-Database {
    $db = $Deploy.database
    $port = [int]$db.port
    $defaults = New-MysqlDefaultsFile $db.root_user $db.root_password $db.host $port
    try {
        if (@(Get-ListenerPids $port).Count -gt 0) {
            try {
                $ver = @(Invoke-Mysql $defaults 'SELECT VERSION();')
                Write-Ok "MySQL 已运行：$($db.host):$port  version=$($ver[0])"
                return $true
            } catch {
                Write-Fail "端口 $port 已被占用但 root 凭据校验失败：$($_.Exception.Message)"
                Write-Host '  请同步修改 config/deploy.json、Admin.NET/Configuration/Database.json 与 wms-ai-agent/.env 的 DB_ROOT_PASSWORD' -ForegroundColor Yellow
                return $false
            }
        }

        Write-Step "端口 $port 未监听，尝试启动 Windows MySQL 服务..."
        foreach ($svcName in @($db.windows_services)) {
            $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
            if ($null -eq $svc) { continue }
            if ($svc.Status -ne 'Running') {
                try {
                    Start-Service -Name $svcName -ErrorAction Stop
                    Write-Ok "已启动 Windows 服务 $svcName"
                } catch {
                    Write-Warn "启动服务 $svcName 需要管理员权限或失败：$($_.Exception.Message)"
                    continue
                }
            }
            for ($i = 0; $i -lt 60; $i++) {
                if (@(Get-ListenerPids $port).Count -gt 0) { break }
                Start-Sleep -Seconds 1
            }
            if (@(Get-ListenerPids $port).Count -gt 0) {
                try {
                    $ver = @(Invoke-Mysql $defaults 'SELECT VERSION();')
                    Write-Ok "MySQL 服务已就绪：$($db.host):$port  version=$($ver[0])"
                    return $true
                } catch {
                    Write-Fail "MySQL 服务已启动但凭据校验失败：$($_.Exception.Message)"
                    return $false
                }
            }
        }

        Write-Step '尝试 Docker 方式启动 MySQL...'
        $docker = Get-ToolPath 'docker'
        if (-not $docker) { Write-Fail '未找到 docker，无法自动拉起数据库'; return $false }
        $info = & $docker info --format '{{.ServerVersion}}' 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Fail 'Docker daemon 未运行，无法自动拉起数据库'; return $false }

        $container = [string]$db.docker_container
        $existing = & $docker ps -a --filter "name=^/$container$" --format '{{.Names}}' 2>$null
        if ($existing -eq $container) {
            & $docker start $container | Out-Null
            Write-Ok "已启动已有容器 $container"
        } else {
            $envArgs = @(
                '-e', "MYSQL_ROOT_PASSWORD=$($db.root_password)",
                '-e', 'MYSQL_DATABASE=admin_wms',
                '-e', 'TZ=Asia/Shanghai'
            )
            $runArgs = @('run', '-d', '--name', $container, '-p', "${port}:3306",
                '--restart', 'unless-stopped') + $envArgs + @([string]$db.docker_image)
            & $docker @runArgs | Out-Null
            if ($LASTEXITCODE -ne 0) { Write-Fail 'Docker 启动 MySQL 容器失败'; return $false }
            Write-Ok "已创建并启动容器 $container ($($db.docker_image))"
        }
        for ($i = 0; $i -lt 90; $i++) {
            if (@(Get-ListenerPids $port).Count -gt 0) {
                try {
                    $ver = @(Invoke-Mysql $defaults 'SELECT VERSION();')
                    Write-Ok "Docker MySQL 就绪：$($db.host):$port  version=$($ver[0])"
                    return $true
                } catch { }
            }
            Start-Sleep -Seconds 1
        }
        Write-Fail 'Docker MySQL 启动超时（90 秒）'
        return $false
    } finally {
        Remove-Item -LiteralPath $defaults -Force -ErrorAction SilentlyContinue
    }
}

if ([string]::IsNullOrEmpty($MyInvocation.ScriptName)) {
    if (Ensure-Database) { exit 0 } else { exit 1 }
}

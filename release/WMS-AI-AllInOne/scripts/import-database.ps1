# 数据库自动导入（幂等无损，防误覆盖现场数据）
param(
    [switch]$Reset,
    [switch]$ConfirmReset,
    [switch]$VerifyOnly
)
. (Join-Path $PSScriptRoot 'common.ps1')
. (Join-Path $PSScriptRoot 'ensure-database.ps1')

$ErrorActionPreference = 'Stop'

if ($Reset -and -not $ConfirmReset) {
    Write-Fail '拒绝重置：--Reset 必须同时传 -ConfirmReset（防止误清现场业务数据）'
    exit 1
}

$manifestPath = Join-Path $DatabaseDir 'manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "缺少基线清单：$manifestPath" }
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json

Write-Step '校验数据库基线完整性（SHA-256）...'
foreach ($prop in $manifest.files.PSObject.Properties) {
    $file = Join-Path $DatabaseDir $prop.Name
    if (-not (Test-Path -LiteralPath $file)) { throw "缺少基线文件：$file" }
    $actual = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
    $expect = [string]$prop.Value.sha256
    if ($actual -ne $expect) { throw "基线文件校验失败：$($prop.Name) sha256=$actual 期望=$expect" }
    Write-Ok "$($prop.Name)  sha256=OK  $([math]::Round($prop.Value.bytes/1KB,1))KB"
}

if (-not (Ensure-Database)) { exit 1 }

$db = $Deploy.database
$defaults = New-MysqlDefaultsFile $db.root_user $db.root_password $db.host ([int]$db.port)
try {
    if ($VerifyOnly) {
        Write-Step '仅校验模式：检查当前库关键表...'
        foreach ($dbName in @($db.databases)) {
            $rows = @(Invoke-Mysql $defaults "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='$dbName';")
            Write-Ok "$dbName 当前表数=$($rows[0])"
        }
        Write-Host 'DATABASE_IMPORT: mode=VERIFY_ONLY status=OK' -ForegroundColor Green
        exit 0
    }

    $mode = if ($Reset) { 'RESET' } else { 'SAFE' }
    if ($Reset) {
        Write-Warn '重置模式：即将 DROP 并重建三库，现场数据将被清空！'
        foreach ($dbName in @($db.databases)) {
            Invoke-Mysql $defaults "DROP DATABASE IF EXISTS ``$dbName``; CREATE DATABASE IF NOT EXISTS ``$dbName`` DEFAULT CHARSET utf8mb4;"
            Write-Ok "已重建空库 $dbName"
        }
    } else {
        # 已初始化判定：系统菜单与业务库位均有数据即视为现场库，绝不覆盖
        $menuCount = 0
        $locCount = 0
        $menuRows = @(Invoke-Mysql $defaults "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='admin_wms' AND TABLE_NAME='sys_menu';")
        if ([int]$menuRows[0] -gt 0) {
            $r = @(Invoke-Mysql $defaults 'SELECT COUNT(*) FROM admin_wms.sys_menu;')
            $menuCount = [int]$r[0]
        }
        $locRows = @(Invoke-Mysql $defaults "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='admin_wms_biz' AND TABLE_NAME='wms_location';")
        if ([int]$locRows[0] -gt 0) {
            $r = @(Invoke-Mysql $defaults 'SELECT COUNT(*) FROM admin_wms_biz.wms_location;')
            $locCount = [int]$r[0]
        }
        $initialized = ($menuCount -gt 0 -and $locCount -gt 0)
        if ($initialized) {
            Write-Warn "检测到已初始化现场库（sys_menu=$menuCount, wms_location=$locCount），跳过基线全量导入，仅幂等补齐 AI 审计/执行单表"
        }
    }

    if (-not $Reset -and $initialized) {
        $importFiles = @('wms_ai_audit.sql')
    } else {
        $importFiles = @('admin_wms.sql', 'admin_wms_biz.sql', 'wms_ai_audit.sql')
    }

    foreach ($name in $importFiles) {
        Write-Step "导入 $name ..."
        Invoke-MysqlFile $defaults (Join-Path $DatabaseDir $name)
        Write-Ok "$name 导入完成"
    }

    # 兜底补齐 AI 建议执行工单表（存在则跳过）
    $extra = Join-Path $DatabaseDir 'extra\ai_execution_order.sql'
    if (Test-Path -LiteralPath $extra) {
        Invoke-MysqlFile $defaults $extra 'admin_wms_biz'
        Write-Ok 'ai_execution_order.sql 幂等补齐完成'
    }

    Write-Step '导入后关键表与表数校验...'
    foreach ($dbName in @($db.databases)) {
        $tables = @(Invoke-Mysql $defaults "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA='$dbName' AND TABLE_TYPE='BASE TABLE';")
        $expectTables = [int]$manifest.files.PSObject.Properties["$dbName.sql"].Value.tables
        if ($tables.Count -lt $expectTables) {
            throw "库 $dbName 表数不足：实际 $($tables.Count)，基线要求 $expectTables"
        }
        $criticalList = @($db.critical_tables.PSObject.Properties[$dbName].Value)
        foreach ($critical in $criticalList) {
            if ($tables -notcontains $critical) {
                throw "库 $dbName 缺少关键表：$critical"
            }
        }
        Write-Ok "$dbName 表数=$($tables.Count)/$expectTables  关键表齐全"
    }

    Write-Host "DATABASE_IMPORT: mode=$mode status=OK databases=3 baseline=$($manifest.baseline_version)" -ForegroundColor Green
    exit 0
} catch {
    Write-Fail $_.Exception.Message
    exit 1
} finally {
    Remove-Item -LiteralPath $defaults -Force -ErrorAction SilentlyContinue
}

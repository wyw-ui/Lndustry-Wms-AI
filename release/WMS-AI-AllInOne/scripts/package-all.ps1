# 整体打包：把前端、后端、数据库基线、AI 与一键脚本组装为独立可运行发布包
param([switch]$Lite, [switch]$NoArchive)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$ProjectRoot = if ($env:WMS_PACKAGE_ROOT) { [System.IO.Path]::GetFullPath($env:WMS_PACKAGE_ROOT) } else { Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) }
$ReleaseRoot = Join-Path $ProjectRoot 'release'
$Target = Join-Path $ReleaseRoot 'WMS-AI-AllInOne'

Write-Host '========================================================' -ForegroundColor Cyan
Write-Host '  WMS-AI 整体打包（前端 + 后端 + 数据库 + AI）' -ForegroundColor Cyan
Write-Host "  源：$ProjectRoot  ->  目标：$Target" -ForegroundColor Cyan
Write-Host '========================================================' -ForegroundColor Cyan

function Copy-Tree([string]$Src, [string]$Dst, [string[]]$ExcludeDirs = @(), [string[]]$ExcludeFiles = @()) {
    if (-not (Test-Path -LiteralPath $Src)) { throw "打包源不存在：$Src" }
    $copyArgs = @($Src, $Dst, '/E', '/R:1', '/W:1', '/NFL', '/NDL', '/NP', '/XJ')
    foreach ($d in $ExcludeDirs) { $copyArgs += @('/XD', $d) }
    foreach ($f in $ExcludeFiles) { $copyArgs += @('/XF', $f) }
    & robocopy @copyArgs | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) { throw "robocopy 失败（exit=$rc）：$Src -> $Dst" }
    Write-Ok "已同步 $Src"
}

Write-Step '1/6 后端编译产物与配置...'
Copy-Tree (Join-Path $ProjectRoot 'Admin.NET\Admin.NET.Web.Entry\bin\Release\net10.0') `
          (Join-Path $Target 'Admin.NET\Admin.NET.Web.Entry\bin\Release\net10.0') @() @('*.pdb')
Copy-Tree (Join-Path $ProjectRoot 'Admin.NET\Admin.NET.Web.Entry\wwwroot') `
          (Join-Path $Target 'Admin.NET\Admin.NET.Web.Entry\wwwroot')
Copy-Tree (Join-Path $ProjectRoot 'Admin.NET\Admin.NET.Application\Configuration') `
          (Join-Path $Target 'Admin.NET\Admin.NET.Application\Configuration')

Write-Step '2/6 前端源码、构建产物与依赖...'
Copy-Tree (Join-Path $ProjectRoot 'Web') (Join-Path $Target 'Web') `
          @('node_modules', 'logs', '.vite') @('stats.html', '*.log')
if (-not $Lite) {
    Copy-Tree (Join-Path $ProjectRoot 'Web\node_modules') (Join-Path $Target 'Web\node_modules') `
              @('.cache', '.vite') @()
} else {
    Write-Warn 'Lite 模式：未打包 Web/node_modules，首次启动前需在 Web 目录执行 pnpm install --frozen-lockfile'
}

Write-Step '3/6 AI 服务与配置...'
# 历史遗留的 .pytest_tmp_* 不删除，由 make_zip.py 在归档阶段直接排除
Copy-Tree (Join-Path $ProjectRoot 'wms-ai-agent') (Join-Path $Target 'wms-ai-agent') `
          @('.pytest_cache', '__pycache__', '.data', '.agent-runs', 'logs', '.pytest_tmp_*') `
          @('*.log', '*.pids', '*.pyc')

Write-Step '4/6 数据库基线完整性复核...'
$dbScript = Join-Path $PSScriptRoot 'import-database.ps1'
& $dbScript -VerifyOnly
if ($LASTEXITCODE -ne 0) { throw '数据库基线校验失败，打包中止' }

Write-Step '5/6 生成版本信息...'
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$mode = if ($Lite) { 'LITE' } else { 'FULL' }
"package=WMS-AI-AllInOne`nversion=1.0.0`nbaseline=1.0.0`nbuilt_at=$stamp`nmode=$mode`n" |
    Set-Content -LiteralPath (Join-Path $Target 'VERSION.txt') -Encoding UTF8
Write-Ok "VERSION.txt ($mode)"

if (-not $NoArchive) {
    Write-Step '6/6 生成 zip 归档（体积较大，请耐心等待）...'
    $zipName = 'WMS-AI-AllInOne-' + (Get-Date -Format 'yyyyMMdd') + $(if ($Lite) { '-lite' } else { '' }) + '.zip'
    $zipPath = Join-Path $ReleaseRoot $zipName
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    # 优先 UTF-8 文件名安全的 Python zipfile 打包器：
    # Windows bsdtar 写 zip 时不对中文名置 UTF-8 标志位，解压后中文文档名乱码，
    # 会造成 check_deployment_freshness.py 误报 MISSING（第 60 轮 M-2 根因修复）。
    $zipMaker = Join-Path $PSScriptRoot 'make_zip.py'
    $pyExe = Get-PythonPath
    if ($pyExe -and (Test-Path -LiteralPath $zipMaker)) {
        & $pyExe $zipMaker $Target $zipPath
        if ($LASTEXITCODE -ne 0) { throw "UTF-8 zip 打包失败（exit=$LASTEXITCODE）" }
    } else {
        Write-Warn '未找到 python 或 make_zip.py，回退 bsdtar（中文文件名可能 OEM 乱码，须复核 freshness）'
        $tar = Join-Path $env:WINDIR 'System32\tar.exe'
        if (-not (Test-Path -LiteralPath $tar)) { $tar = Get-ToolPath 'tar.exe' }
        if (-not (Test-Path -LiteralPath $tar)) { throw '未找到 Windows 自带 tar.exe，无法生成 zip；可加 -NoArchive 仅生成目录' }
        & $tar -a -cf $zipPath -C $ReleaseRoot 'WMS-AI-AllInOne'
        if ($LASTEXITCODE -ne 0) { throw "tar 打包失败（exit=$LASTEXITCODE）" }
    }
    Write-Ok "归档完成：$zipPath  ($([math]::Round((Get-Item $zipPath).Length/1GB,2)) GB)"
} else {
    Write-Warn '已指定 -NoArchive，仅生成目录包'
}

Write-Host 'PACKAGE_ALL: OK' -ForegroundColor Green

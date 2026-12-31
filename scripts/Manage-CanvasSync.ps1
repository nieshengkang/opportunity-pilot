<#
.SYNOPSIS
管理当前 Git 工作树的本机研发全景。默认仅查询，需 Windows PowerShell 5.1、Python 和 Git。
.PARAMETER Action
start 在空闲本机端口启动自动同步，已有实例则复用。status 显示状态和网址。
stop 请求当前项目正常退出。install 启动并为当前用户添加登录自启。
uninstall 只删除当前工作树的登录快捷方式。移动或删除项目前请先 uninstall 和 stop。
.PARAMETER NoOpen
start 时不打开浏览器。登录自启始终在后台运行。
.EXAMPLE
.\scripts\Manage-CanvasSync.ps1 -Action start -NoOpen
.NOTES
此入口不会启用局域网。需分享时先 stop，在 .ai/project-config.json 明确设置
canvas.lanSharing 为 true，再用 python scripts/canvas_panel.py --lan <本机私网 IPv4>
前台启动。分享依赖 Node.js，仅读取五类状态计数。关闭前台进程可停止分享。
#>
[CmdletBinding()]
param(
    [ValidateSet('start', 'status', 'stop', 'install', 'uninstall')]
    [string]$Action = 'status',
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$panel = Join-Path $PSScriptRoot 'canvas_panel.py'
# 同名项目与同一仓库的其他工作树有各自的登录项。
$bytes = [Text.Encoding]::UTF8.GetBytes($root.ToLowerInvariant())
$sha = [Security.Cryptography.SHA256]::Create()
try { $hash = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '') }
finally { $sha.Dispose() }
$startup = [Environment]::GetFolderPath('Startup', 'DoNotVerify')
$link = Join-Path $startup ("StarterCanvas-" + $hash.Substring(0, 20) + ".lnk")
$hostPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = '-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' +
             $PSCommandPath + '" -Action start -NoOpen'

function Set-CanvasLogin([bool]$Enable) {
    $exists = Test-Path -LiteralPath $link -PathType Leaf
    if (-not $Enable -and -not $exists) { return }
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    if ($exists -and ($shortcut.TargetPath -ne $hostPath -or $shortcut.Arguments -ne $arguments)) {
        throw "同名快捷方式指向其他目标，已保留原文件。$link"
    }
    if (-not $Enable) {
        Remove-Item -LiteralPath $link
    } elseif (-not $exists) {
        $shortcut.TargetPath = $hostPath
        $shortcut.Arguments = $arguments
        $shortcut.WorkingDirectory = $root
        $shortcut.WindowStyle = 7
        $shortcut.Save()
    }
}

# 即使项目已禁用全景或 Python 已卸载，也允许撤销登录项。
if ($Action -eq 'uninstall') {
    Set-CanvasLogin $false
    Write-Output '{"loginEnabled":false}'
    return
}

if (-not (Test-Path -LiteralPath (Join-Path $root '.git')) -or
    -not (Test-Path -LiteralPath $panel -PathType Leaf)) {
    throw '请在已初始化的独立 Git 项目中使用。'
}
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source

function Get-CanvasState {
    $raw = & $python -I -B -X utf8 $panel status
    if ($LASTEXITCODE -ne 0) { throw '读取全景状态失败。请检查 Git 和 Python。' }
    $state = $raw | ConvertFrom-Json
    # 进程可能异常退出，核对本机服务后才允许复用缓存地址。
    if ($state.active -and $state.url -match '^http://127\.0\.0\.1:[0-9]{1,5}/$') {
        try {
            $request = [Net.HttpWebRequest]::Create($state.url + 'revision.json')
            $request.Proxy = $null
            $request.AllowAutoRedirect = $false
            $request.Timeout = $request.ReadWriteTimeout = 1500
            $response = $request.GetResponse()
            try {
                $reader = [IO.StreamReader]::new($response.GetResponseStream())
                $live = $reader.ReadToEnd() | ConvertFrom-Json
                if ($live.watching -and $live.pid -eq $state.pid -and $live.url -eq $state.url) {
                    return $live
                }
            } finally { $response.Dispose() }
        } catch { Write-Verbose '本机服务尚未就绪。' }
    }
    return $null
}

function Start-CanvasWatch {
    $watchArgs = @('-I', '-B', '-X', 'utf8', ('"' + $panel + '"'), 'watch', '--no-open')
    $process = Start-Process -FilePath $python -WorkingDirectory $root -WindowStyle Hidden -PassThru -ArgumentList $watchArgs
    $start = [DateTime]::UtcNow
    do {
        Start-Sleep -Milliseconds 350
        $current = Get-CanvasState
        if ($current) { return $current }
        # 同时双击时另一个进程可能先取得写锁，等待首轮同步完成。
        $elapsed = ([DateTime]::UtcNow - $start).TotalSeconds
    } until (($process.HasExited -and $elapsed -ge 4) -or $elapsed -ge 45)
    throw '未确认全景已启动。请查询 status，或前台运行 python scripts/canvas_panel.py --no-open 查看原因。'
}

$originalEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $current = Get-CanvasState
    if ($Action -eq 'stop') {
        # 通过原生工作树信号退出，不按进程名或缓存的 PID 结束进程。
        & $python -I -B -X utf8 $panel stop
        if ($LASTEXITCODE -ne 0) { throw '停止请求失败。' }
        if ($current) {
            $owner = Get-Process -Id $current.pid -ErrorAction SilentlyContinue
            if ($owner -and -not $owner.WaitForExit(15000)) {
                throw '已请求退出，后台仍在收尾。请稍后用 status 复查。'
            }
        }
        $current = Get-CanvasState
    } elseif ($Action -in 'start', 'install') {
        if (-not $current) { $current = Start-CanvasWatch }
        if ($Action -eq 'install') {
            Set-CanvasLogin $true
        } elseif (-not $NoOpen) {
            Start-Process -FilePath $current.url
        }
    }
    [pscustomobject]@{
        active = [bool]$current
        url = $current.url
        pid = $current.pid
        loginEnabled = Test-Path -LiteralPath $link -PathType Leaf
        error = $current.error
        remoteError = $current.remoteError
    } | ConvertTo-Json -Compress
} finally {
    [Console]::OutputEncoding = $originalEncoding
}

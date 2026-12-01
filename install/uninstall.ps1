# DnD-CharBuilder: удаление конструктора персонажа. Лежит в папке install установки; зовёт «uninstall_Windows.bat»
# рядом с ним, кнопка «Удалить» лаунчера — тоже.
#
# Удаляет установленную папку, ярлыки установки (рабочий стол, меню «Пуск») и запись о местоположении; сохранённых героев не
# трогает. Удаляет только папку с install-state.json: другую, корень диска и личную папку пользователя — никогда. Что
# поставил установщик заодно (install-state.json: uv со всем, что он скачал, или только скачанные им версии Python),
# удаляет только по выбору в окне (-Tools remove).
#
# -Gui — окно удаления (uninstall-window.ps1): вопрос, галочка про uv и Python, ход удаления. -Force — то же без окна и
# без вопросов, ход текстом в stdout (так окно зовёт движок из временной копии скрипта, так проверяют); без -Gui и
# -Force — отказ. -Tools keep|remove — что делать с поставленными инструментами (по умолчанию keep).
# -Target — папка установки (по умолчанию: родитель папки этого скрипта, если он установка; иначе из записи о местоположении;
# иначе %LOCALAPPDATA%\Programs\DnD-CharBuilder). -DesktopDir, -StartMenuDir, -LocationDir — где искать ярлыки и запись
# о местоположении (для проверки во временных папках). -WaitPid — до любых изменений ждать выхода процесса с этим pid
# (лаунчер закрывает своё окно), не вышел за -WaitSeconds (30; задаётся для проверок) — отказ без изменений.
param(
    [string]$Target = '',
    [string]$DesktopDir = '',
    [string]$StartMenuDir = '',
    [string]$LocationDir = '',
    [switch]$Gui,
    [switch]$Force,
    [ValidateSet('keep', 'remove')][string]$Tools = 'keep',
    [int]$WaitPid = 0,
    [int]$WaitSeconds = 30
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot 'install-common.ps1')

if (-not $Gui -and -not $Force) {
    Write-Host 'Укажите -Gui (окно удаления) или -Force (без окна и без вопросов).'
    exit 1
}
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Target -and (Test-Installed $Root)) { $Target = $Root }
if (-not $Target) { $Target = Find-Installed $LocationDir }
if (-not $Target) { $Target = Get-DefaultTarget }
if ($Gui) {
    . (Join-Path $PSScriptRoot 'uninstall-window.ps1')
    Show-UninstallWindow -Target $Target -DesktopDir $DesktopDir -StartMenuDir $StartMenuDir -LocationDir $LocationDir `
        -WaitPid $WaitPid -WaitSeconds $WaitSeconds -ScriptFolder $PSScriptRoot
    return
}
$App = Get-AppFolder $Target
# Установка прежней раскладки (до папки game) — конструктор в корне установки.
if (-not (Test-Path -LiteralPath (Join-Path $App 'start.py'))) { $App = Join-Path $Target 'CharEngine' }


function Remove-Tools($tools) {
    <# Убрать то, что поставила установка: uv со всем скачанным им или только скачанные версии Python. #>
    $uv = $tools.Uv
    if ($tools.What -eq 'uv') {
        $pythonDir = (& $uv python dir)
        $toolDir = (& $uv tool dir)
        & $uv cache clean
        foreach ($dir in @($pythonDir, $toolDir)) {
            if ($dir -and (Test-Path -LiteralPath $dir)) { Remove-Item -LiteralPath $dir -Recurse -Force }
        }
        $uvDir = Split-Path -Parent $uv
        foreach ($exe in @('uv.exe', 'uvx.exe', 'uvw.exe')) {
            $path = Join-Path $uvDir $exe
            if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force }
        }
        Write-Host 'Удалены uv, скачанный им Python и кеш'
    } elseif ($tools.What -eq 'python') {
        & $uv python uninstall @($tools.Pythons)
        Write-Host "Удалён Python: $($tools.Pythons -join ', ')"
    }
}


function Uninstall-Constructor {
    <# Все фазы удаления по порядку; отказ — исключение с текстом для игрока. #>
    if ($WaitPid -and (Get-Process -Id $WaitPid -ErrorAction SilentlyContinue)) {
        Write-Host "Жду, пока закроется процесс $WaitPid (лаунчер)"
        if (-not (Wait-ProcessExit $WaitPid $WaitSeconds)) {
            throw "процесс $WaitPid не закрылся за $WaitSeconds с: ничего не удалено"
        }
    }
    $problem = Get-UninstallProblem $Target
    if ($problem) { throw "ничего не удалено ($Target). $problem" }

    $state = Read-InstallState $Target
    # Папки ярлыков и записи: параметр → запись установки → настоящая (Get-RecordedDirs).
    $recorded = Get-RecordedDirs $state $DesktopDir $StartMenuDir $LocationDir
    $desktop = Get-DesktopDir $recorded.Desktop
    $menu = Get-StartMenuDir $recorded.StartMenu
    $tools = Get-UninstallTools $state
    if ($Tools -eq 'keep') { $tools.What = $null }
    # Повтор после неудачи стёр часть папки: без окружения сервер не остановить (и uv создал бы его заново).
    if ($tools.Uv -and (Test-Path -LiteralPath (Join-Path $App 'start.py')) -and (Test-Path -LiteralPath (Get-LauncherPython $Target))) {
        Write-Host 'Останавливаю конструктор'
        & $tools.Uv run --no-sync --directory $App start.py --stop
    }
    [void](Remove-AppShortcuts $Target $state $desktop $menu)
    Enter-TempFolder
    Remove-InstallFolder $Target
    Remove-Location $Target $recorded.Location
    Write-Host "Удалено: $Target и ярлыки"
    Remove-Tools $tools
    Write-Host 'Готово.' -ForegroundColor Green
}


try {
    Uninstall-Constructor
} catch {
    Write-Host ''
    Write-Host "Ошибка: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

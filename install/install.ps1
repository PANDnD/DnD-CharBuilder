# DnD-CharBuilder: установка и обновление конструктора персонажа. Лежит в папке install среза; зовёт его
# «install_Windows.bat» из корня среза.
#
# Без -Silent открывает окно установки (install-window.ps1): оно спрашивает папку и ярлыки и само зовёт этот скрипт
# с -Silent скрытым процессом. С -Silent ставит без окна и без вопросов, ход пишет текстом в stdout. Обновление из
# лаунчера — `-Auto -Source <срез> -Target <папка> -WaitPid <pid лаунчера>`: окно сразу на ходе обновления, ярлыки как
# есть, в конце лаунчер запускается сам, временная папка обновления убирается (install-window.ps1).
#
# Ставит uv (если его нет; Python 3.14 и библиотеки сервера uv скачивает сам), копирует конструктор в
# постоянную папку (обновление: заменяет то, что пришло в новой версии; окружение .venv, последняя папка
# героя и журнал сервера остаются; прежние файлы установщика из корня — $OldRootNames — убирает), делает ярлык на окно-лаунчер (рабочий стол и меню «Пуск» — по выбору, в корне установки — всегда) и
# запускает лаунчер. Что поставлено заодно (uv; версии Python, скачанные для конструктора), записывается в
# install-state.json вместе с путями созданных ярлыков: это предлагает удалить uninstall.ps1. Где стоит установка —
# в location.json (install-common.ps1). Окружение — на выпущенном Python 3.14 ($PythonRequest): предварительная
# версия, найденная у игрока, не берётся, uv скачивает выпущенную.
#
# -Target — папка установки (по умолчанию %LOCALAPPDATA%\Programs\DnD-CharBuilder); -Source — распакованный срез
# (по умолчанию корень среза — родитель папки этого скрипта); -DesktopDir, -StartMenuDir, -LocationDir — куда класть ярлыки и запись о
# местоположении (по умолчанию настоящие; другие — для проверки во временных папках); -NoDesktopShortcut,
# -NoStartMenuShortcut — без такого ярлыка (а сделанный раньше убрать); -KeepShortcuts — ярлыки только там, где они
# уже есть (обновление из лаунчера, чтобы не вернуть снятый); -NoStart — не запускать лаунчер в конце; -WaitPid — до
# любых изменений ждать выхода процесса с этим pid (лаунчер закрывает своё окно), не вышел за -WaitSeconds (30; задаётся
# для проверок) — ошибка без изменений.
param(
    [string]$Target = '',
    [string]$Source = '',
    [string]$DesktopDir = '',
    [string]$StartMenuDir = '',
    [string]$LocationDir = '',
    [switch]$Silent,
    [switch]$Auto,
    [int]$WaitPid = 0,
    [int]$WaitSeconds = 30,
    [switch]$NoDesktopShortcut,
    [switch]$NoStartMenuShortcut,
    [switch]$KeepShortcuts,
    [switch]$NoStart
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot 'install-common.ps1')

if (-not $Source) { $Source = Split-Path -Parent $PSScriptRoot }
if (-not $Target) { $Target = Get-DefaultTarget }
if (-not $Silent) {
    . (Join-Path $PSScriptRoot 'install-window.ps1')
    Show-InstallWindow -Target $Target -Source $Source -DesktopDir $DesktopDir -StartMenuDir $StartMenuDir `
        -LocationDir $LocationDir -NoStart:$NoStart -Auto:$Auto -WaitPid $WaitPid -WaitSeconds $WaitSeconds `
        -PowerShellFile $PSCommandPath
    return
}
$StateFile = Join-Path $Target $StateName
$App = Get-AppFolder $Target
# Установка прежней раскладки (до папки game): конструктор и справочники лежали в корне установки.
$OldApp = Join-Path $Target 'CharEngine'
$OldRoots = @('CharEngine', 'system')
# Папки от корня установки, внутрь которых обновление спускается, а не заменяет их целиком: на пути к $App,
# где лежит то, что живёт только в установленной папке ($Local).
$Descend = @('game', 'game\engines', 'game\engines\CharEngine')
# Батники прежней установки: ярлыки на них заменены ярлыком на лаунчер, обновление их убирает.
$OldPlayer = Join-Path $Target 'player'
# Файлы установщика в корне установки прежней раскладки (до папки install), прежние заглушки для старых лаунчеров и
# копия version.json из корня прежних срезов (версия — в папке конструктора): обновление убирает их из корня установки
# — только с этими именами.
$OldRootNames = @('install.ps1', 'install-common.ps1', 'install-ui.ps1', 'install-window.ps1', 'uninstall.ps1',
                  'uninstall-window.ps1', 'Установить.bat', 'Удалить.bat', 'install.sh', 'uninstall.sh',
                  'Установить.command', 'Удалить.command', 'version.json')
# Что живёт только в установленной папке: при обновлении не заменяется, из скачанной папки не копируется.
$Local = @('.venv', '.last-hero', '.server.pid', 'server.log', 'install-state.json')
# Какой Python брать окружению: выпущенный 3.14, не предварительный (3.14.0rc1 подходит под «3.14» проекта,
# но библиотеки сервера на нём не встают). Нижняя граница — 3.14.1: «>=3.14.0» uv считает выполненным и для
# 3.14.0rc1. Нет такого среди установленных — uv скачивает сам.
$PythonRequest = '>=3.14.1,<3.15'


function Step($text) { Write-Host ''; Write-Host "== $text" -ForegroundColor Cyan }


function Find-Uv {
    <# Путь к uv: по PATH или там, куда его ставит установщик Astral; нет — $null. #>
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $own = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (Test-Path -LiteralPath $own) { return $own }
    return $null
}


function Install-Uv {
    <# Официальный установщик uv в %USERPROFILE%\.local\bin, без правки PATH: путь к нему установка знает сама (Find-Uv). #>
    $env:UV_INSTALL_DIR = Join-Path $env:USERPROFILE '.local\bin'
    $env:UV_NO_MODIFY_PATH = '1'
    Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression
    $uv = Join-Path $env:UV_INSTALL_DIR 'uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) { throw "uv не встал: нет $uv" }
    return $uv
}


function Copy-Over($from, $to, $rel = '') {
    <# Заменить в $to всё, что есть в $from; что есть только в $to (окружение, настройки) — не трогать. В папки
       $Descend ($rel — путь $from от корня установки) спускается, остальные заменяет целиком. #>
    New-Item -ItemType Directory -Force -Path $to | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $from -Force) {
        if ($Local -contains $item.Name) { continue }
        $dest = Join-Path $to $item.Name
        $itemRel = if ($rel) { Join-Path $rel $item.Name } else { $item.Name }
        if ($item.PSIsContainer -and $Descend -contains $itemRel) { Copy-Over $item.FullName $dest $itemRel; continue }
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
    }
}


function Move-OldInstall {
    <# Установка прежней раскладки: последняя папка героя — в новый $App (если там своей нет), старые папки корня
       ($OldRoots) — прочь вместе со старым окружением: новое собирает uv sync. Зовётся после Copy-Over. Установка —
       папка с $StateFile: папку разработки с CharEngine в корне не трогает. #>
    if (-not (Test-Path -LiteralPath $OldApp) -or -not (Test-Path -LiteralPath $StateFile)) { return }
    $hero = Join-Path $OldApp '.last-hero'
    if ((Test-Path -LiteralPath $hero) -and -not (Test-Path -LiteralPath (Join-Path $App '.last-hero'))) {
        Copy-Item -LiteralPath $hero -Destination (Join-Path $App '.last-hero')
    }
    foreach ($name in $OldRoots) {
        $old = Join-Path $Target $name
        if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
    }
    Write-Host 'прежняя раскладка установки убрана, последняя папка героя перенесена'
}


function Managed-Python($uv) {
    <# Скачанные uv версии Python 3.14 — их ключи («cpython-3.14.8-windows-x86_64-none»), без повторов. #>
    return @(& $uv python list --only-installed --managed-python 3.14 |
             Where-Object { $_ } | ForEach-Object { ($_ -split '\s+')[0] } | Sort-Object -Unique)
}


function Remove-OldPlayer {
    <# Батники прежней установки (`player\Персонаж - …bat`): ярлыки на них заменены ярлыком на лаунчер. Только в
       установке (с $StateFile); остальное в папке `player` не трогает, пустую папку убирает. #>
    if (-not (Test-Path -LiteralPath $StateFile)) { return }
    foreach ($bat in $OldBatNames) {
        $path = Join-Path $OldPlayer $bat
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force; Write-Host "убран прежний батник: $bat" }
    }
    if ((Test-Path -LiteralPath $OldPlayer) -and -not (Get-ChildItem -LiteralPath $OldPlayer -Force | Select-Object -First 1)) {
        Remove-Item -LiteralPath $OldPlayer -Force
    }
}


function Remove-OldRoot {
    <# Файлы $OldRootNames в корне установки — прочь (только файлы с этими именами; установка в непустую чужую папку не
       идёт, Test-ForeignFolder). #>
    $removed = @()
    foreach ($name in $OldRootNames) {
        $path = Join-Path $Target $name
        if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path -Force; $removed += $name }
    }
    if ($removed) { Write-Host "убраны прежние файлы установщика из корня: $($removed -join ', ')" }
}


function Copy-Install($uv) {
    <# Фаза «копирую»: останавливает прежнюю версию, заменяет файлы, переносит установку прежней раскладки, убирает
       её батники и прежние файлы установщика из корня. Запуск из самой установленной папки ничего не копирует. #>
    $same = (Test-Path -LiteralPath $Target) -and ((Get-FullPath $Source) -eq (Get-FullPath $Target))
    if ($same) {
        Write-Host 'запущено из установленной папки — копировать нечего'
        return
    }
    foreach ($running in @($App, $OldApp)) {
        if (Test-Path -LiteralPath (Join-Path $running 'start.py')) {
            Write-Host 'останавливаю прежнюю версию'
            & $uv run --no-sync --directory $running start.py --stop
        }
    }
    Copy-Over $Source $Target
    Move-OldInstall
    Remove-OldPlayer
    Remove-OldRoot
}


function Sync-Environment($uv, $state) {
    <# Фаза «Python и библиотеки»: uv sync на выпущенном Python. Возвращает версии Python, скачанные установкой:
       прежние из install-state.json и те, что появились сейчас. #>
    $pythonBefore = Managed-Python $uv
    & $uv sync --directory $App --python $PythonRequest
    if ($LASTEXITCODE -ne 0) { throw "uv sync: код $LASTEXITCODE" }
    if (-not (Test-Path -LiteralPath (Get-LauncherPython $Target))) { throw "в окружении нет pythonw.exe: $(Get-LauncherPython $Target)" }
    return @(@($state.python_downloaded) + @(Managed-Python $uv | Where-Object { $pythonBefore -notcontains $_ }) |
             Where-Object { $_ -is [string] } | Sort-Object -Unique)
}


function Set-Shortcuts {
    <# Фаза «ярлыки»: рабочий стол и меню «Пуск» — по флагам или (-KeepShortcuts) по тому, что есть сейчас; запасной
       ярлык в корне установки — всегда. Прежние ярлыки на батники убираются. Возвращает пути ярлыков рабочего стола и
       меню «Пуск», которые теперь есть (их убирает удаление; запасной уходит с папкой). #>
    $wantDesktop = -not $NoDesktopShortcut
    $wantMenu = -not $NoStartMenuShortcut
    if ($KeepShortcuts) {
        $had = Get-ShortcutWanted $Target $DesktopDir $StartMenuDir
        $wantDesktop, $wantMenu = $had.Desktop, $had.StartMenu
    }
    Remove-OldShortcuts $Target $DesktopDir $StartMenuDir
    $made = @()
    foreach ($place in @(@{ Dir = $DesktopDir; Want = $wantDesktop; Name = 'рабочий стол' },
                         @{ Dir = $StartMenuDir; Want = $wantMenu; Name = 'меню «Пуск»' })) {
        $path = Join-Path $place.Dir "$ShortcutName.lnk"
        if (Update-AppShortcut $path $place.Want $Target) {
            Write-Host "  $($place.Name): $path"
            $made += $path
        }
    }
    if (-not $made) { Write-Host '  на рабочем столе и в меню «Пуск» ярлыков нет' }
    # Запасной ярлык в корне установки — всегда, при любых флагах: уходит вместе с папкой, в `shortcuts` не пишется.
    $spare = Join-Path $Target "$ShortcutName.lnk"
    if (Update-AppShortcut $spare $true $Target) { Write-Host "  папка установки: $spare" }
    return $made
}


function Save-State($uvOurs, $pythonOurs, $uv, $shortcuts, $recorded) {
    <# install-state.json (что поставлено заодно, какие ярлыки созданы и переопределённые папки ярлыков и записи о
       местоположении — пусто, если настоящие) и запись о местоположении установки. #>
    [ordered]@{ uv_installed = $uvOurs; python_downloaded = @($pythonOurs | Where-Object { $_ }); uv = $uv
                shortcuts = @($shortcuts | Where-Object { $_ }); desktop_dir = $recorded.Desktop
                start_menu_dir = $recorded.StartMenu; location_dir = $recorded.Location } |
        ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $StateFile -Encoding UTF8
    Write-Location $Target $LocationDir
}


function Install-Constructor {
    <# Все фазы установки по порядку. #>
    if ($WaitPid -and (Get-Process -Id $WaitPid -ErrorAction SilentlyContinue)) {
        Step "Жду, пока закроется процесс $WaitPid (лаунчер)"
        if (-not (Wait-ProcessExit $WaitPid $WaitSeconds)) {
            throw "процесс $WaitPid не закрылся за $WaitSeconds с: ничего не изменено"
        }
    }
    $problem = Get-TargetProblem $Target $Source
    if ($problem) { throw $problem }
    if (-not (Test-Path -LiteralPath (Join-Path $Source "$AppRel\start.py"))) { throw "в $Source нет конструктора ($AppRel\start.py)" }
    if ((Test-ForeignFolder $Target) -and (Get-FullPath $Source) -ne (Get-FullPath $Target)) {
        throw "в папке $Target лежат чужие файлы: выберите другую или пустую"
    }

    # Папки ярлыков и записи: параметр → запись прежней установки → настоящая (Get-RecordedDirs).
    $state = Read-InstallState $Target
    $recorded = Get-RecordedDirs $state $DesktopDir $StartMenuDir $LocationDir
    $script:DesktopDir = Get-DesktopDir $recorded.Desktop
    $script:StartMenuDir = Get-StartMenuDir $recorded.StartMenu
    $script:LocationDir = $recorded.Location

    Step 'uv'
    $uvOurs = [bool]($state -and $state.uv_installed)
    $uv = Find-Uv
    if ($uv) {
        Write-Host "есть: $uv"
    } else {
        Write-Host 'нет — ставлю (официальный установщик astral.sh)'
        $uv = Install-Uv
        $uvOurs = $true
    }

    Step "Копирую в $Target"
    Copy-Install $uv
    Get-ChildItem -LiteralPath $Target -Recurse -File | Unblock-File

    Step 'Python и библиотеки (в первый раз — пара минут)'
    $pythonOurs = Sync-Environment $uv $state

    Step 'Ярлыки'
    $shortcuts = Set-Shortcuts
    Save-State $uvOurs $pythonOurs $uv $shortcuts $recorded

    if ($NoStart) { Write-Host ''; Write-Host 'Установлено.'; return }
    Step 'Запускаю конструктор'
    Start-Launcher $Target
    Write-Host ''
    Write-Host 'Готово.' -ForegroundColor Green
}


try {
    Install-Constructor
} catch {
    Write-Host ''
    Write-Host "Ошибка: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# DnD-CharBuilder: установка и обновление конструктора персонажа. Зовёт «Установить.bat» из корня среза.
#
# Ставит uv (если его нет; Python 3.14 и библиотеки сервера uv скачивает сам), копирует конструктор в
# постоянную папку (обновление: заменяет то, что пришло в новой версии; окружение .venv, последняя папка
# героя и журнал сервера остаются), делает ярлыки на рабочем столе и запускает конструктор. Что поставлено
# заодно (uv; версии Python, скачанные для конструктора), записывается в install-state.json: это предлагает
# удалить uninstall.ps1. Окружение — на выпущенном Python 3.14 ($PythonRequest): предварительная версия,
# найденная у игрока, не берётся, uv скачивает выпущенную.
#
# -Target, -Desktop, -NoStart — для проверки установки во временной папке.
param(
    [string]$Target = (Join-Path $env:LOCALAPPDATA 'Programs\DnD-CharBuilder'),
    [string]$Desktop = [Environment]::GetFolderPath('Desktop'),
    [switch]$NoStart
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Source = $PSScriptRoot
$StateFile = Join-Path $Target 'install-state.json'
$App = Join-Path $Target 'CharEngine'
# Ярлык на рабочем столе → батник конструктора.
$Shortcuts = [ordered]@{
    'Конструктор персонажа' = 'Конструктор персонажа.bat'
    'Повышение уровня'      = 'Повышение уровня.bat'
}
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
    <# Официальный установщик uv в %USERPROFILE%\.local\bin, без правки PATH: ярлыки передают путь сами. #>
    $env:UV_INSTALL_DIR = Join-Path $env:USERPROFILE '.local\bin'
    $env:UV_NO_MODIFY_PATH = '1'
    Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression
    $uv = Join-Path $env:UV_INSTALL_DIR 'uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) { throw "uv не встал: нет $uv" }
    return $uv
}


function Copy-Over($from, $to) {
    <# Заменить в $to всё, что есть в $from; что есть только в $to (окружение, настройки) — не трогать. #>
    New-Item -ItemType Directory -Force -Path $to | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $from -Force) {
        if ($Local -contains $item.Name) { continue }
        $dest = Join-Path $to $item.Name
        if ($item.PSIsContainer -and $item.Name -eq 'CharEngine') { Copy-Over $item.FullName $dest; continue }
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
    }
}


function Managed-Python($uv) {
    <# Скачанные uv версии Python 3.14 — их ключи («cpython-3.14.8-windows-x86_64-none»), без повторов. #>
    return @(& $uv python list --only-installed --managed-python 3.14 |
             Where-Object { $_ } | ForEach-Object { ($_ -split '\s+')[0] } | Sort-Object -Unique)
}


function Make-Shortcuts($uv) {
    <# Ярлыки на батники конструктора; папка uv — в PATH самого ярлыка, перезаходить в Windows не нужно. #>
    $shell = New-Object -ComObject WScript.Shell
    $uvDir = Split-Path -Parent $uv
    foreach ($name in $Shortcuts.Keys) {
        $link = $shell.CreateShortcut((Join-Path $Desktop "$name.lnk"))
        $link.TargetPath = $env:ComSpec
        $link.Arguments = '/c set "PATH=' + $uvDir + ';%PATH%" && "' + (Join-Path $App $Shortcuts[$name]) + '"'
        $link.WorkingDirectory = $App
        $link.Description = "DnD-CharBuilder: $name"
        $link.Save()
    }
}


Step 'uv'
$state = $null
if (Test-Path -LiteralPath $StateFile) { $state = Get-Content -LiteralPath $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json }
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
$same = (Test-Path -LiteralPath $Target) -and
        ((Resolve-Path -LiteralPath $Source).Path.TrimEnd('\') -eq (Resolve-Path -LiteralPath $Target).Path.TrimEnd('\'))
if ($same) {
    Write-Host 'запущено из установленной папки — копировать нечего'
} else {
    if (Test-Path -LiteralPath (Join-Path $App 'start.py')) {
        Write-Host 'останавливаю прежнюю версию'
        & $uv run --no-sync --directory $App start.py --stop
    }
    Copy-Over $Source $Target
}
Get-ChildItem -LiteralPath $Target -Recurse -File | Unblock-File

Step 'Python и библиотеки (в первый раз — пара минут)'
$pythonBefore = Managed-Python $uv
& $uv sync --directory $App --python $PythonRequest
if ($LASTEXITCODE -ne 0) { throw "uv sync: код $LASTEXITCODE" }
# Скачанные установкой версии: прежние из install-state.json и те, что появились сейчас.
$pythonOurs = @(@($state.python_downloaded) + @(Managed-Python $uv | Where-Object { $pythonBefore -notcontains $_ }) |
                Where-Object { $_ -is [string] } | Sort-Object -Unique)

Step 'Ярлыки на рабочем столе'
Make-Shortcuts $uv
$Shortcuts.Keys | ForEach-Object { Write-Host "  $_" }

$firstRun = -not (Test-Path -LiteralPath (Join-Path $App '.last-hero'))
# Без «&»: путь героя перетаскивают на ярлык «Повышение уровня», а cmd режет по «&» строку без кавычек.
$heroes = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Герои DnD'
[ordered]@{ uv_installed = $uvOurs; python_downloaded = $pythonOurs; uv = $uv } |
    ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $StateFile -Encoding UTF8

if ($NoStart) { Write-Host ''; Write-Host 'Установлено (без запуска).'; return }
Step 'Запускаю конструктор'
if ($firstRun) {
    Write-Host "папка героев: $heroes"
    & $uv run --directory $App start.py --folder $heroes
} else {
    & $uv run --directory $App start.py
}
Write-Host ''
Write-Host 'Готово. Дальше конструктор запускается ярлыком на рабочем столе.' -ForegroundColor Green

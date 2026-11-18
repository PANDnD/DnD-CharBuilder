# DnD-CharBuilder: удаление конструктора персонажа. Зовёт «Удалить.bat».
#
# Удаляет установленную папку и ярлыки на рабочем столе; сохранённых героев не трогает. Что поставил
# установщик заодно (install-state.json: uv со всем, что он скачал, или только скачанные им версии Python), удаляет
# только после отдельного «да».
#
# -Target, -Desktop — для проверки во временной папке; -Force — без вопроса об удалении конструктора;
# -Tools ask|keep|remove — что делать с поставленными инструментами (по умолчанию спросить).
param(
    [string]$Target = (Join-Path $env:LOCALAPPDATA 'Programs\DnD-CharBuilder'),
    [string]$Desktop = [Environment]::GetFolderPath('Desktop'),
    [switch]$Force,
    [ValidateSet('ask', 'keep', 'remove')][string]$Tools = 'ask'
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$StateFile = Join-Path $Target 'install-state.json'
$App = Join-Path $Target 'game\engines\CharEngine'
# Установка прежней раскладки (до папки game) — конструктор в корне установки.
if (-not (Test-Path -LiteralPath (Join-Path $App 'start.py'))) { $App = Join-Path $Target 'CharEngine' }
$Shortcuts = @('Конструктор персонажа', 'Повышение уровня')


function Ask($question, [bool]$default) {
    <# Да/нет в окне; пустой ответ — $default. #>
    $hint = if ($default) { '[Д/н]' } else { '[д/Н]' }
    $answer = (Read-Host "$question $hint").Trim().ToLower()
    if (-not $answer) { return $default }
    return @('д', 'да', 'y', 'yes') -contains $answer
}


function Done { if (-not $Force) { Read-Host 'Нажмите Enter, чтобы закрыть окно' | Out-Null } }


if (-not (Test-Path -LiteralPath $Target)) {
    Write-Host "Конструктор не установлен: нет папки $Target"
    Done
    return
}
if (-not $Force -and -not (Ask "Удалить конструктор персонажа ($Target) и его ярлыки? Сохранённые герои останутся." $true)) {
    Write-Host 'Ничего не удалено.'
    Done
    return
}

$state = $null
if (Test-Path -LiteralPath $StateFile) { $state = Get-Content -LiteralPath $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json }
$uv = if ($state -and $state.uv -and (Test-Path -LiteralPath $state.uv)) { $state.uv } else { $null }

# Что из инструментов удалить: решается до удаления папки, вопрос — один.
$what = $null
if ($uv -and $state.uv_installed) {
    $what = 'uv'
    $question = "uv поставил установщик конструктора. Удалить uv вместе со всем, что он скачал (Python, библиотеки, кеш)? Если вы пользуетесь uv для другого — ответьте «нет»."
} elseif ($uv -and @($state.python_downloaded | Where-Object { $_ -is [string] }).Count) {
    $what = 'python'
    $pythons = @($state.python_downloaded | Where-Object { $_ -is [string] })
    $question = "Для конструктора скачан Python ($($pythons -join ', ')). Удалить его?"
}
if ($what) {
    $remove = switch ($Tools) { 'remove' { $true } 'keep' { $false } default { Ask $question $false } }
    if (-not $remove) { $what = $null }
}

if ($uv -and (Test-Path -LiteralPath (Join-Path $App 'start.py'))) {
    Write-Host 'Останавливаю конструктор'
    & $uv run --no-sync --directory $App start.py --stop
}
foreach ($name in $Shortcuts) {
    $link = Join-Path $Desktop "$name.lnk"
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force }
}
Set-Location -LiteralPath $env:TEMP
Remove-Item -LiteralPath $Target -Recurse -Force
Write-Host "Удалено: $Target и ярлыки"

if ($what -eq 'uv') {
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
} elseif ($what -eq 'python') {
    & $uv python uninstall @pythons
    Write-Host "Удалён Python: $($pythons -join ', ')"
}
Write-Host 'Готово.' -ForegroundColor Green
Done

# DnD-CharBuilder: общее для установки (install.ps1), её окна (install-window.ps1) и удаления (uninstall.ps1).
# Подключается точкой: `. (Join-Path $PSScriptRoot 'install-common.ps1')`. При подключении ничего не делает: только
# константы и функции. Ярлык конструктора — один, на окно-лаунчер (`pythonw.exe -m launcher`); `New-AppShortcut` зовут
# и установка, и лаунчер.

$AppRel = 'game\engines\CharEngine'
$StateName = 'install-state.json'
$ShortcutName = 'Конструктор персонажа PANDnD'
# Прежние имена ярлыков: на батники `player\Персонаж - …` (прежняя установка) и «Конструктор персонажа» на лаунчер
# (ранняя сборка, до имени с PANDnD). Миграция убирает такие ярлыки (рабочий стол, меню «Пуск»), а новый создаёт под
# $ShortcutName; чужие одноимённые остаются.
$OldShortcutNames = @('Конструктор персонажа', 'Повышение уровня')
$AllShortcutNames = @($ShortcutName) + $OldShortcutNames
$OldBatNames = @('Персонаж - Конструктор.bat', 'Персонаж - Повышение уровня.bat')


function Get-DefaultTarget {
    <# Папка установки по умолчанию. #>
    return Join-Path $env:LOCALAPPDATA 'Programs\DnD-CharBuilder'
}


function Get-FullPath($Path) {
    <# Полный путь без хвостового «\» — для сравнения путей. #>
    return [IO.Path]::GetFullPath($Path).TrimEnd('\')
}


function Get-AppFolder($Target) {
    <# Папка конструктора внутри установки. #>
    return Join-Path $Target $AppRel
}


function Get-LauncherPython($Target) {
    <# Интерпретатор окна-лаунчера (без консоли) в окружении установки. #>
    return Join-Path (Get-AppFolder $Target) '.venv\Scripts\pythonw.exe'
}


function Test-Installed($Target) {
    <# Папка — установка конструктора: в ней лежит install-state.json. #>
    return [bool]$Target -and (Test-Path -LiteralPath (Join-Path $Target $StateName))
}


function Read-InstallState($Target) {
    <# Содержимое install-state.json или $null, если файла нет. #>
    $file = Join-Path $Target $StateName
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    return Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json
}


function Get-TargetProblem($Path, $Source = $null) {
    <# Чем путь не годится для установки или удаления, текстом для игрока; $null — годится. Пустой и относительный путь,
       корень диска, личная папка пользователя, неверная запись пути; с $Source — ещё папка установки и распакованный
       архив друг в друге (копирование зациклилось бы или стёрло источник). #>
    if (-not $Path -or -not $Path.Trim()) { return 'Укажите папку установки.' }
    if ($Path -notmatch '^([A-Za-z]:[\\/]|\\\\)') { return 'Путь должен быть полным: с буквой диска (D:\Игры\…).' }
    try { $full = Get-FullPath $Path } catch { return 'Путь записан неверно.' }
    if ([IO.Path]::GetPathRoot($full).TrimEnd('\') -eq $full) { return 'Корень диска не годится: выберите папку.' }
    if ($full -eq (Get-FullPath $env:USERPROFILE)) { return 'Личная папка пользователя не годится: выберите вложенную папку.' }
    if (Test-Path -LiteralPath $Path -PathType Leaf) { return 'Это файл, а не папка.' }
    if ($Source) {
        $src = Get-FullPath $Source
        $inside = { param($a, $b) $a.StartsWith($b + '\', [StringComparison]::OrdinalIgnoreCase) }
        if ($full -ne $src -and ((& $inside $full $src) -or (& $inside $src $full))) {
            return 'Папка установки и папка с распакованным архивом не могут лежать одна внутри другой.'
        }
    }
    return $null
}


function Test-ForeignFolder($Path) {
    <# В папке что-то лежит, и это не установка конструктора: ставить прямо в неё нельзя (удаление стирает папку
       установки целиком). #>
    if (-not (Test-Path -LiteralPath $Path -PathType Container) -or (Test-Installed $Path)) { return $false }
    return [bool](Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)
}


function Get-LocationFile($LocationDir = '') {
    <# Запись о местоположении установки: %LOCALAPPDATA%\DnD-CharBuilder\location.json; $LocationDir — другая папка
       (для проверок). #>
    if (-not $LocationDir) { $LocationDir = Join-Path $env:LOCALAPPDATA 'DnD-CharBuilder' }
    return Join-Path $LocationDir 'location.json'
}


function Read-Location($LocationDir = '') {
    <# Папка установки из записи о местоположении; $null — записи нет или она не читается. #>
    $file = Get-LocationFile $LocationDir
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    $record = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($record -and $record.target -is [string] -and $record.target) { return $record.target }
    return $null
}


function Write-Location($Target, $LocationDir = '') {
    <# Записать, где стоит установка: её читают окно установки и лаунчер. #>
    $file = Get-LocationFile $LocationDir
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $file) | Out-Null
    [ordered]@{ target = $Target } | ConvertTo-Json | Set-Content -LiteralPath $file -Encoding UTF8
}


function Remove-Location($Target, $LocationDir = '') {
    <# Убрать запись о местоположении, если она указывает на $Target (чужую установку не трогает); пустую папку записи
       тоже. #>
    $file = Get-LocationFile $LocationDir
    $recorded = Read-Location $LocationDir
    if (-not $recorded -or (Get-FullPath $recorded) -ne (Get-FullPath $Target)) { return }
    Remove-Item -LiteralPath $file -Force
    $dir = Split-Path -Parent $file
    if (-not (Get-ChildItem -LiteralPath $dir -Force | Select-Object -First 1)) { Remove-Item -LiteralPath $dir -Force }
}


function Find-Installed($LocationDir = '', $Fallback = '') {
    <# Где уже стоит конструктор: по записи о местоположении, иначе в $Fallback (по умолчанию — место по умолчанию);
       $null — нигде. #>
    if (-not $Fallback) { $Fallback = Get-DefaultTarget }
    foreach ($candidate in @((Read-Location $LocationDir), $Fallback)) {
        if ($candidate -and (Test-Installed $candidate)) { return $candidate }
    }
    return $null
}


function Get-RecordedDirs($state, $DesktopDir = '', $StartMenuDir = '', $LocationDir = '') {
    <# Папки ярлыков и записи о местоположении, о которых знает установка: явный параметр, иначе запись в
       install-state.json (`desktop_dir`, `start_menu_dir`, `location_dir`), иначе пусто — «настоящая папка», её берёт
       Get-DesktopDir / Get-StartMenuDir / Get-LocationFile заново (перенесённый «Рабочий стол» находится). Установка
       записывает в состояние только переопределённые папки. Возвращает @{ Desktop; StartMenu; Location }. #>
    $pick = { param($override, $name) if ($override) { return $override }
              if ($state -and $state.$name -is [string] -and $state.$name) { return $state.$name }
              return '' }
    return @{ Desktop = (& $pick $DesktopDir 'desktop_dir'); StartMenu = (& $pick $StartMenuDir 'start_menu_dir')
              Location = (& $pick $LocationDir 'location_dir') }
}


function Get-DesktopDir($Override = '') {
    <# Рабочий стол игрока (или $Override). #>
    if ($Override) { return $Override }
    return [Environment]::GetFolderPath('Desktop')
}


function Get-StartMenuDir($Override = '') {
    <# Папка «Программы» меню «Пуск» игрока (или $Override). #>
    if ($Override) { return $Override }
    return [Environment]::GetFolderPath('Programs')
}


function New-AppShortcut($Path, $Target) {
    <# Ярлык конструктора (имя — $ShortcutName) по пути $Path (перезаписывает): окно-лаунчер установки $Target. Без cmd и без
       PATH: окну uv не нужен. #>
    $app = Get-AppFolder $Target
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
    $link.TargetPath = Get-LauncherPython $Target
    $link.Arguments = '-m launcher'
    $link.WorkingDirectory = $app
    $link.IconLocation = (Join-Path $app 'launcher\icon.ico') + ',0'
    $link.Description = 'DnD-CharBuilder: конструктор персонажа D&D'
    $link.Save()
}


function Get-ShortcutKind($Path, $Target) {
    <# Чей ярлык по пути $Path: none — нет; ours — на лаунчер этой установки; old — на батник `player\Персонаж - …`
       этой установки (прежняя раскладка); foreign — чужой. #>
    if (-not (Test-Path -LiteralPath $Path)) { return 'none' }
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
    if ($link.TargetPath -eq (Get-LauncherPython $Target) -and $link.Arguments -eq '-m launcher') { return 'ours' }
    $player = Join-Path $Target 'player'
    foreach ($bat in $OldBatNames) {
        if ($link.Arguments.IndexOf((Join-Path $player $bat), [StringComparison]::OrdinalIgnoreCase) -ge 0) { return 'old' }
    }
    return 'foreign'
}


function Update-AppShortcut($Path, [bool]$Want, $Target) {
    <# Привести ярлык по пути $Path к желаемому: нужен — создать (прежний наш или старый заменяется); не нужен — убрать
       наш или старый. Чужой одноимённый файл не трогается. Вернуть $true, если наш ярлык теперь есть. #>
    $kind = Get-ShortcutKind $Path $Target
    if ($kind -eq 'foreign') {
        Write-Host "  пропускаю ${Path}: там чужой ярлык с таким именем"
        return $false
    }
    if ($Want) {
        New-AppShortcut $Path $Target
        return $true
    }
    if ($kind -ne 'none') { Remove-Item -LiteralPath $Path -Force }
    return $false
}


function Get-ShortcutWanted($Target, $DesktopDir, $StartMenuDir) {
    <# Какие ярлыки у установки сейчас есть — под новым или прежним именем, наши и прежние: @{ Desktop = …; StartMenu = … }. #>
    $has = @{}
    foreach ($place in @(@{ Key = 'Desktop'; Dir = $DesktopDir }, @{ Key = 'StartMenu'; Dir = $StartMenuDir })) {
        $has[$place.Key] = $false
        foreach ($name in $AllShortcutNames) {
            if ((Get-ShortcutKind (Join-Path $place.Dir "$name.lnk") $Target) -in @('ours', 'old')) { $has[$place.Key] = $true }
        }
    }
    return $has
}


function Remove-OldShortcuts($Target, $DesktopDir, $StartMenuDir) {
    <# Ярлыки под прежними именами ($OldShortcutNames) на рабочем столе и в меню «Пуск» — прочь, если они этой установки
       (на её батники или на её лаунчер); чужие одноимённые остаются. Новый ярлык создаёт `Update-AppShortcut` под
       $ShortcutName. #>
    foreach ($dir in @($DesktopDir, $StartMenuDir)) {
        foreach ($name in $OldShortcutNames) {
            $path = Join-Path $dir "$name.lnk"
            if ((Get-ShortcutKind $path $Target) -in @('ours', 'old')) {
                Remove-Item -LiteralPath $path -Force
                Write-Host "  убран прежний ярлык: $path"
            }
        }
    }
}


function Remove-AppShortcuts($Target, $State, $DesktopDir, $StartMenuDir) {
    <# Удаление: записанные установкой ярлыки (`shortcuts` в install-state.json) и ярлыки под новым и прежними именами
       на рабочем столе и в меню «Пуск» — только наши и прежние, чужие остаются. Возвращает убранные пути. #>
    $paths = @($State.shortcuts | Where-Object { $_ -is [string] }) +
             @($AllShortcutNames | ForEach-Object { (Join-Path $DesktopDir "$_.lnk"), (Join-Path $StartMenuDir "$_.lnk") })
    $removed = @()
    foreach ($path in ($paths | Sort-Object -Unique)) {
        if ((Get-ShortcutKind $path $Target) -in @('ours', 'old')) {
            Remove-Item -LiteralPath $path -Force
            $removed += $path
        }
    }
    return $removed
}


function Start-Launcher($Target) {
    <# Запустить окно-лаунчер установки $Target: без консоли, не ждёт его закрытия. #>
    Start-Process -FilePath (Get-LauncherPython $Target) -ArgumentList '-m', 'launcher' -WorkingDirectory (Get-AppFolder $Target)
}


function Remove-InstallFolder($Target) {
    <# Стереть папку установки так, чтобы повтор был возможен: сначала всё, кроме install-state.json (занятый файл не
       обрывает остальное), и только если ничего не заняло — сам файл и папка. Занято — исключение «занято: …»,
       install-state.json на месте. #>
    $failures = @()
    foreach ($item in @(Get-ChildItem -LiteralPath $Target -Force | Where-Object { $_.Name -ne $StateName })) {
        Remove-Item -LiteralPath $item.FullName -Recurse -Force -ErrorAction SilentlyContinue -ErrorVariable errors
        $failures += $errors
    }
    if ($failures) {
        # Первая ошибка — сам занятый файл; следующие — папки над ним, которые из-за него не опустели.
        $first = $failures[0]
        $path = if ($first.TargetObject -is [IO.FileSystemInfo]) { $first.TargetObject.FullName } else { "$($first.TargetObject)" }
        throw "занято: $path ($($first.Exception.Message)). Закройте программу, которая его держит, и повторите удаление"
    }
    Remove-Item -LiteralPath (Join-Path $Target $StateName) -Force
    Remove-Item -LiteralPath $Target -Force
}


function Enter-TempFolder {
    <# Уйти рабочей папкой процесса в %TEMP%: рабочая папка внутри удаляемой установки не даёт её стереть («используется
       другим процессом»). Set-Location одной сессии PowerShell этого не делает — папка процесса меняется отдельно. #>
    Set-Location -LiteralPath $env:TEMP
    [Environment]::CurrentDirectory = $env:TEMP
}


function Wait-ProcessExit($ProcessId, $Seconds = 30) {
    <# Дождаться выхода процесса (лаунчера, чьё окно закрывается): $true — его уже нет или он вышел; $false — жив через
       $Seconds секунд (тогда ничего не менять). #>
    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $process) { return $true }
    return [bool]$process.WaitForExit([int]($Seconds * 1000))
}


function Get-UninstallProblem($Target) {
    <# Почему $Target удалять нельзя, текстом для игрока; $null — можно: папка есть, она не корень диска и не личная
       папка, в ней лежит install-state.json (удаление стирает папку целиком). #>
    if (-not (Test-Path -LiteralPath $Target)) { return "Конструктор не установлен: нет папки $Target." }
    $problem = Get-TargetProblem $Target
    if ($problem) { return $problem }
    if (-not (Test-Installed $Target)) { return "В папке нет ${StateName}: это не установка конструктора." }
    return $null
}


function Get-UninstallTools($state) {
    <# Что из инструментов поставила установка (install-state.json $state) и можно убрать при удалении:
       @{ What = 'uv' | 'python' | $null; Uv = путь uv на диске; Pythons = скачанные ею версии Python }. Без uv на диске
       убирать нечем — What = $null. #>
    $uv = if ($state -and $state.uv -and (Test-Path -LiteralPath $state.uv)) { $state.uv } else { $null }
    $pythons = @($state.python_downloaded | Where-Object { $_ -is [string] })
    $what = $null
    if ($uv -and $state.uv_installed) { $what = 'uv' } elseif ($uv -and $pythons.Count) { $what = 'python' }
    return @{ What = $what; Uv = $uv; Pythons = $pythons }
}


function Remove-UpdateFolder($Source, $TempDir = '') {
    <# После обновления из лаунчера — убрать его временную папку (скачанный архив и распакованный срез $Source внутри
       неё). Только папку, лежащую прямо в %TEMP% ($TempDir) и названную `DnD-CharBuilder-update-…`: срез из «Загрузок»
       и всё остальное не трогается. Возвращает убранную папку или $null (нечего или нельзя). Ошибка удаления — исключение. #>
    if (-not $TempDir) { $TempDir = $env:TEMP }
    $folder = Split-Path -Parent (Get-FullPath $Source)
    if (-not $folder -or (Split-Path -Parent $folder) -ne (Get-FullPath $TempDir)) { return $null }
    if (-not (Split-Path -Leaf $folder).StartsWith('DnD-CharBuilder-update-', [StringComparison]::OrdinalIgnoreCase)) { return $null }
    if (-not (Test-Path -LiteralPath $folder -PathType Container)) { return $null }
    Remove-Item -LiteralPath $folder -Recurse -Force
    return $folder
}

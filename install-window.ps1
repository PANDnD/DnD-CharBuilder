# DnD-CharBuilder: окно установки конструктора (WinForms, Windows PowerShell 5.1: на первой установке ничего, кроме
# него, нет). Подключается из install.ps1 без -Silent; вся работа — `Show-InstallWindow`; общее для окон — install-ui.ps1.
#
# Страница 1: папка установки, два ярлыка, «Установить» (или «Обновить», если конструктор уже стоит: путь — из записи о
# местоположении, только для чтения, галочки — по ярлыкам, которые есть). Страница 2: ход установки; тяжёлую часть делает
# скрытый процесс `powershell -File install.ps1 -Silent …`.
#
# -Auto (обновление из лаунчера): страницы 1 нет, окно сразу на ходе, путь — $Target, ярлыки как есть (-KeepShortcuts),
# вопросов нет; конструктор в конце запускается сам, без галочки. После успеха окно убирает временную папку обновления
# (`Remove-UpdateFolder`): дочерний процесс к этому времени уже вышел и не читает срез.

. (Join-Path $PSScriptRoot 'install-ui.ps1')


function New-InstallPages($form, $ui, $update, $had, $target) {
    <# Страница 1 (путь, ярлыки, кнопки) и страница хода с галочкой «Запустить конструктор»; элементы — в $ui. #>
    $ui.Page1 = New-Control 'Panel' $form 0 0 600 320
    $p = $ui.Page1
    $intro = if ($update) { 'Конструктор уже установлен — он будет обновлён. Герои и настройки останутся.' }
             else { 'Конструктор персонажа D&D будет установлен на этот компьютер.' }
    [void](New-Control 'Label' $p 20 20 560 22 $intro)
    [void](New-Control 'Label' $p 20 62 560 20 'Папка установки:')
    $ui.Path = New-Control 'TextBox' $p 20 86 450 26 $target
    $ui.Path.ReadOnly = $update
    $ui.Browse = New-Control 'Button' $p 480 84 100 28 'Изменить…'
    $ui.Browse.Enabled = -not $update
    $ui.Desktop = New-Control 'CheckBox' $p 20 134 400 24 'Ярлык на рабочем столе'
    $ui.Desktop.Checked = [bool]$had.Desktop
    $ui.Menu = New-Control 'CheckBox' $p 20 164 400 24 'Ярлык в меню «Пуск»'
    $ui.Menu.Checked = [bool]$had.StartMenu
    $ui.Install = New-Control 'Button' $p 370 272 100 30 $(if ($update) { 'Обновить' } else { 'Установить' })
    $ui.Cancel = New-Control 'Button' $p 480 272 100 30 'Отмена'
    New-RunPage $form $ui
    $ui.Run = New-Control 'CheckBox' $ui.Page2 20 276 340 24 'Запустить конструктор'
    $ui.Run.Visible = $false
    $form.AcceptButton = $ui.Install
    $form.CancelButton = $ui.Cancel
}


function Confirm-TargetPath($ui, $Source) {
    <# Путь установки из поля: годится ли он. Чужие файлы в папке — предложить подпапку «DnD-CharBuilder» (удаление
       стирает папку установки целиком, чужое в ней пропало бы); «Да» подставляет подпапку и проверяет заново. #>
    while ($true) {
        $path = $ui.Path.Text.Trim()
        $problem = Get-TargetProblem $path $Source
        if ($problem) {
            [void][Windows.Forms.MessageBox]::Show($problem, $ui.Title, 'OK', 'Warning')
            return $false
        }
        if (-not (Test-ForeignFolder $path)) { return $true }
        $answer = [Windows.Forms.MessageBox]::Show('В этой папке уже есть файлы. Установить в подпапку «DnD-CharBuilder»?',
                                                   $ui.Title, 'YesNo', 'Question')
        if ($answer -ne 'Yes') { return $false }
        $ui.Path.Text = Join-Path $path 'DnD-CharBuilder'
    }
}


function Get-InstallArguments($ui, $Options) {
    <# Командная строка `install.ps1 -Silent …` по выбору в окне. Окно запускает конструктор само (по галочке), поэтому
       -NoStart; в -Auto запуск — дело установки, и -NoStart идёт дальше, только если он был задан окну. #>
    $arguments = '-Silent -Target ' + (Quote-Argument $Options.Target) + ' -Source ' + (Quote-Argument $Options.Source)
    foreach ($name in @('DesktopDir', 'StartMenuDir', 'LocationDir')) {
        if ($Options[$name]) { $arguments += " -$name " + (Quote-Argument $Options[$name]) }
    }
    if ($Options.WaitPid) { $arguments += " -WaitPid $($Options.WaitPid) -WaitSeconds $($Options.WaitSeconds)" }
    if ($Options.Auto) {
        $arguments += ' -KeepShortcuts'
        if ($Options.NoStart) { $arguments += ' -NoStart' }
        return $arguments
    }
    $arguments += ' -NoStart'
    if (-not $ui.Desktop.Checked) { $arguments += ' -NoDesktopShortcut' }
    if (-not $ui.Menu.Checked) { $arguments += ' -NoStartMenuShortcut' }
    return $arguments
}


function Show-InstallWindow {
    param([string]$Target, [string]$Source, [string]$DesktopDir, [string]$StartMenuDir, [string]$LocationDir,
          [switch]$NoStart, [switch]$Auto, [int]$WaitPid = 0, [int]$WaitSeconds = 30, [string]$PowerShellFile)
    Initialize-Window
    $existing = if ($Auto) { $Target } else { Find-Installed $LocationDir $Target }
    $update = [bool]$existing
    if ($update) { $Target = $existing }
    $recorded = Get-RecordedDirs (Read-InstallState $Target) $DesktopDir $StartMenuDir $LocationDir
    $desktop = Get-DesktopDir $recorded.Desktop
    $menu = Get-StartMenuDir $recorded.StartMenu
    $had = if ($update) { Get-ShortcutWanted $Target $desktop $menu } else { @{ Desktop = $true; StartMenu = $true } }
    $title = if ($update) { 'Обновление конструктора персонажа D&D' } else { 'Установка конструктора персонажа D&D' }

    $form = New-WindowForm $title $Source
    $ui = @{ Title = $title }
    New-InstallPages $form $ui $update $had $Target
    $ui.LogFile = Join-Path $env:TEMP ('DnD-CharBuilder-install-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
    $ui.Run.Checked = -not $NoStart
    $options = @{ File = $PowerShellFile; Source = $Source; DesktopDir = $DesktopDir; StartMenuDir = $StartMenuDir
                  LocationDir = $LocationDir; WaitPid = $WaitPid; WaitSeconds = $WaitSeconds; Auto = [bool]$Auto
                  NoStart = [bool]$NoStart }
    $begin = {
        $ui.Page1.Visible = $false
        $ui.Page2.Visible = $true
        $ui.Status.Text = if ($update) { 'Идёт обновление…' } else { 'Идёт установка…' }
        $ui.Target = $ui.Path.Text.Trim()
        $options.Target = $ui.Target
        Start-ChildPowerShell $ui $PowerShellFile (Get-InstallArguments $ui $options)
    }

    $ui.Cancel.Add_Click({ $form.Close() })
    $ui.Browse.Add_Click({
        $dialog = New-Object Windows.Forms.FolderBrowserDialog
        $dialog.Description = 'Папка установки конструктора'
        if (Test-Path -LiteralPath $ui.Path.Text) { $dialog.SelectedPath = $ui.Path.Text }
        if ($dialog.ShowDialog($form) -eq 'OK') { $ui.Path.Text = $dialog.SelectedPath }
    })
    $ui.Install.Add_Click({
        if (-not $update -and -not (Confirm-TargetPath $ui $Source)) { return }
        & $begin
    })
    $ui.Timer.Add_Tick({
        if (-not (Step-Run $ui $form 'Готово.' 'Установка не удалась.')) { return }
        if (-not $ui.Ok) { return }
        if (-not $Auto) { $ui.Run.Visible = $true; return }
        try {
            $removed = Remove-UpdateFolder $Source
            if ($removed) { Add-LogLine $ui "Временная папка обновления убрана: $removed" }
        } catch {
            Add-LogLine $ui "Временную папку обновления убрать не удалось: $($_.Exception.Message)"
        }
    })
    $ui.Close.Add_Click({
        if ($ui.Ok -and $ui.Run.Checked -and -not $Auto) { Start-Launcher $ui.Target }
        $form.Close()
    })
    $form.Add_FormClosing({ param($sender, $e) if ($ui.Running) { $e.Cancel = $true } })
    $form.Add_Shown({
        if ($Auto) { & $begin } else { [void]$ui.Install.Focus() }   # иначе путь в поле выделен целиком
    })
    [void]$form.ShowDialog()
}

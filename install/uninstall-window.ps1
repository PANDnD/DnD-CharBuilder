# DnD-CharBuilder: окно удаления конструктора (WinForms, как окно установки: install-ui.ps1). Подключается из
# uninstall.ps1 с -Gui; вся работа — `Show-UninstallWindow`.
#
# Страница 1: вопрос, при необходимости галочка «Удалить также uv и Python, которые поставил установщик» (только если
# install-state.json говорит, что они его; по умолчанию выключена), «Удалить»/«Отмена». Удалить нельзя (нет
# install-state.json, корень диска, личная папка) — вместо вопроса причина и «Закрыть». Страница 2: ход и «Готово».
#
# Окно живёт, пока папка удаляется: движок — `uninstall.ps1 -Force` из временной копии (сам скрипт и install-common.ps1
# лежат в удаляемой папке), скрытым процессом с рабочей папкой %TEMP%; сам процесс окна к началу удаления тоже переходит
# в %TEMP%. Копия убирается после выхода движка.

. (Join-Path $PSScriptRoot 'install-ui.ps1')


function New-UninstallPages($form, $ui, $Target, $problem, $tools) {
    <# Страница 1: вопрос или причина отказа; страница хода. Элементы — в $ui. #>
    $ui.Page1 = New-Control 'Panel' $form 0 0 600 320
    $p = $ui.Page1
    if ($problem) {
        [void](New-Control 'Label' $p 20 20 560 22 'Удалить конструктор не получится:')
        [void](New-Control 'Label' $p 20 54 560 90 $problem)
        $ui.Cancel = New-Control 'Button' $p 480 272 100 30 'Закрыть'
    } else {
        [void](New-Control 'Label' $p 20 20 560 22 'Удалить конструктор персонажа D&D? Сохранённые герои останутся.')
        [void](New-Control 'Label' $p 20 54 560 40 "Папка: $Target")
        if ($tools.What) {
            $ui.Tools = New-Control 'CheckBox' $p 20 130 560 24 'Удалить также uv и Python, которые поставил установщик'
            $hint = if ($tools.What -eq 'uv') { 'uv и всё, что он скачал: Python, библиотеки, кеш. Если вы пользуетесь uv для другого, не включайте.' }
                    else { 'Будут удалены скачанные для конструктора версии Python: ' + ($tools.Pythons -join ', ') + '.' }
            [void](New-Control 'Label' $p 42 158 538 44 $hint)
        }
        $ui.Delete = New-Control 'Button' $p 370 272 100 30 'Удалить'
        $ui.Cancel = New-Control 'Button' $p 480 272 100 30 'Отмена'
        $form.AcceptButton = $ui.Delete
    }
    New-RunPage $form $ui
    $form.CancelButton = $ui.Cancel
}


function Get-UninstallArguments($ui, $Options) {
    <# Командная строка `uninstall.ps1 -Force …` по выбору в окне. #>
    $tools = if ($ui.Tools -and $ui.Tools.Checked) { 'remove' } else { 'keep' }
    $arguments = "-Force -Tools $tools -Target " + (Quote-Argument $Options.Target)
    foreach ($name in @('DesktopDir', 'StartMenuDir', 'LocationDir')) {
        if ($Options[$name]) { $arguments += " -$name " + (Quote-Argument $Options[$name]) }
    }
    if ($Options.WaitPid) { $arguments += " -WaitPid $($Options.WaitPid) -WaitSeconds $($Options.WaitSeconds)" }
    return $arguments
}


function Copy-UninstallScripts($ScriptFolder) {
    <# Временная копия движка удаления и общих функций: скрипт в удаляемой папке стереть нельзя, пока он запущен.
       Возвращает папку копии. #>
    $work = Join-Path $env:TEMP ('DnD-CharBuilder-uninstall-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    foreach ($name in @('uninstall.ps1', 'install-common.ps1')) {
        Copy-Item -LiteralPath (Join-Path $ScriptFolder $name) -Destination $work
    }
    return $work
}


function Show-UninstallWindow {
    param([string]$Target, [string]$DesktopDir, [string]$StartMenuDir, [string]$LocationDir, [int]$WaitPid = 0,
          [int]$WaitSeconds = 30, [string]$ScriptFolder)
    Enter-TempFolder
    Initialize-Window
    $problem = Get-UninstallProblem $Target
    $tools = if ($problem) { @{ What = $null } } else { Get-UninstallTools (Read-InstallState $Target) }
    $title = 'Удаление конструктора персонажа D&D'
    $iconRoot = if (Test-Path -LiteralPath (Join-Path $Target "$AppRel\launcher\icon.ico")) { $Target } else { Split-Path -Parent $ScriptFolder }

    $form = New-WindowForm $title $iconRoot
    $ui = @{ Title = $title }
    New-UninstallPages $form $ui $Target $problem $tools
    $ui.LogFile = Join-Path $env:TEMP ('DnD-CharBuilder-uninstall-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
    $options = @{ Target = $Target; DesktopDir = $DesktopDir; StartMenuDir = $StartMenuDir; LocationDir = $LocationDir
                  WaitPid = $WaitPid; WaitSeconds = $WaitSeconds }

    $ui.Cancel.Add_Click({ $form.Close() })
    if ($ui.Delete) {
        $ui.Delete.Add_Click({
            $ui.Page1.Visible = $false
            $ui.Page2.Visible = $true
            $ui.Status.Text = 'Идёт удаление…'
            $ui.Work = Copy-UninstallScripts $ScriptFolder
            Start-ChildPowerShell $ui (Join-Path $ui.Work 'uninstall.ps1') (Get-UninstallArguments $ui $options) $env:TEMP
        })
    }
    $ui.Timer.Add_Tick({
        if (-not (Step-Run $ui $form 'Готово. Конструктор удалён.' 'Удаление не удалось.')) { return }
        try {
            Remove-Item -LiteralPath $ui.Work -Recurse -Force
        } catch {
            Add-LogLine $ui "Временную копию скрипта убрать не удалось: $($_.Exception.Message)"
        }
    })
    $ui.Close.Add_Click({ $form.Close() })
    $form.Add_FormClosing({ param($sender, $e) if ($ui.Running) { $e.Cancel = $true } })
    [void]$form.ShowDialog()
}

# DnD-CharBuilder: общее для окон установки (install-window.ps1) и удаления (uninstall-window.ps1) — WinForms на Windows
# PowerShell 5.1: форма со значком, элементы в пикселях при 96 dpi, страница хода и скрытый дочерний процесс с
# построчным выводом. Подключается точкой, при подключении ничего не делает (кроме имени шрифта).
#
# Тяжёлую часть окно не делает само: оно запускает скрытый `powershell -File …` (Start-ChildPowerShell), читает его вывод
# асинхронно по таймеру (Read-ChildOutput) и не замирает. Весь вывод идёт ещё и в журнал в %TEMP% ($ui.LogFile).
# Обработчики событий формы пишутся в той функции, что показывает форму (она ещё на стеке, пока окно открыто): так их
# переменные видны, а общие функции — те же, что у остального сценария.

$WindowFont = 'Segoe UI'


function Initialize-Window {
    <# Сборки WinForms, чёткий текст на экране с масштабом (иначе Windows растягивает окно) и стили Windows. #>
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    if (-not ('Win.Dpi' -as [type])) {
        Add-Type -Namespace Win -Name Dpi -MemberDefinition '[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
    }
    [void][Win.Dpi]::SetProcessDPIAware()
    [Windows.Forms.Application]::EnableVisualStyles()
    # Размеры задаются в пикселях при 96 dpi, окно умножает их на масштаб экрана само (автомасштаб WinForms в
    # PowerShell ломает окно: шрифт крупнеет, а размеры остаются).
    $script:WindowScale = [Drawing.Graphics]::FromHwnd([IntPtr]::Zero).DpiX / 96
}


function Get-Px($Value) {
    <# Пиксели при 96 dpi → пиксели экрана. #>
    return [int][Math]::Round($Value * $script:WindowScale)
}


function New-Control($Type, $Parent, $X, $Y, $Width, $Height, $Text = '') {
    <# Элемент окна `System.Windows.Forms.<Type>` на месте и размера в пикселях при 96 dpi. #>
    $control = New-Object "System.Windows.Forms.$Type"
    $control.Location = New-Object Drawing.Point((Get-Px $X), (Get-Px $Y))
    $control.Size = New-Object Drawing.Size((Get-Px $Width), (Get-Px $Height))
    $control.Text = $Text
    if ($Type -eq 'Label') { $control.AutoSize = $false; $control.UseMnemonic = $false }
    $Parent.Controls.Add($control)
    return $control
}


function New-WindowForm($Title, $IconRoot) {
    <# Пустая форма: фиксированный размер, значок конструктора из установки или распакованного среза $IconRoot. #>
    $form = New-Object Windows.Forms.Form
    $form.Text = $Title
    $form.AutoScaleMode = 'None'
    $form.ClientSize = New-Object Drawing.Size((Get-Px 600), (Get-Px 320))
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.StartPosition = 'CenterScreen'
    $form.Font = New-Object Drawing.Font($WindowFont, 9)
    $icon = Join-Path $IconRoot "$AppRel\launcher\icon.ico"
    if (Test-Path -LiteralPath $icon) { $form.Icon = New-Object Drawing.Icon($icon) }
    return $form
}


function New-RunPage($form, $ui) {
    <# Страница хода: статус, неопределённый индикатор, поле вывода, «Закрыть» (закрыта, пока идёт работа). Элементы —
       в словарь $ui; в нём же состояние: Title, Running, Ok, LogFile, Timer. #>
    $ui.Page2 = New-Control 'Panel' $form 0 0 600 320
    $ui.Page2.Visible = $false
    $ui.Status = New-Control 'Label' $ui.Page2 20 18 560 22 ''
    $ui.Progress = New-Control 'ProgressBar' $ui.Page2 20 46 560 16
    $ui.Progress.Style = 'Marquee'
    $ui.Log = New-Control 'TextBox' $ui.Page2 20 76 560 180
    $ui.Log.Multiline = $true
    $ui.Log.ReadOnly = $true
    $ui.Log.ScrollBars = 'Vertical'
    $ui.Log.Font = New-Object Drawing.Font('Consolas', 9)
    $ui.Close = New-Control 'Button' $ui.Page2 480 272 100 30 'Закрыть'
    $ui.Close.Enabled = $false
    $ui.Running = $false
    $ui.Ok = $false
    $ui.Timer = New-Object Windows.Forms.Timer
    $ui.Timer.Interval = 100
}


function Quote-Argument($Value) {
    <# Значение для командной строки дочернего процесса: в кавычках, без хвостового «\» (он съел бы кавычку). #>
    return '"' + $Value.TrimEnd('\') + '"'
}


function Add-LogLine($ui, $Line) {
    <# Строка в поле хода и в журнал. #>
    $Line = $Line.TrimStart([char]0xFEFF)
    $ui.Log.AppendText($Line + [Environment]::NewLine)
    [IO.File]::AppendAllText($ui.LogFile, $Line + [Environment]::NewLine, (New-Object Text.UTF8Encoding($false)))
}


function Start-ChildPowerShell($ui, $File, $Arguments, $WorkingDirectory = '') {
    <# Скрытый `powershell -File $File $Arguments` с перехваченным выводом (UTF-8); читатели строк асинхронные. #>
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $PSHOME 'powershell.exe'
    $psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ' + (Quote-Argument $File) + ' ' + $Arguments
    if ($WorkingDirectory) { $psi.WorkingDirectory = $WorkingDirectory }
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    Add-LogLine $ui ('powershell.exe ' + $psi.Arguments)
    $ui.Running = $true
    $ui.Process = [Diagnostics.Process]::Start($psi)
    $ui.OutTask = $ui.Process.StandardOutput.ReadLineAsync()
    $ui.ErrTask = $ui.Process.StandardError.ReadLineAsync()
    $ui.Timer.Start()
}


function Read-ChildOutput($ui) {
    <# Забрать готовые строки обоих потоков; поток кончился — задача сбрасывается. Вернуть $true, когда кончились оба. #>
    foreach ($stream in @(@{ Task = 'OutTask'; Reader = 'StandardOutput' }, @{ Task = 'ErrTask'; Reader = 'StandardError' })) {
        while ($ui[$stream.Task] -and $ui[$stream.Task].IsCompleted) {
            $line = $ui[$stream.Task].Result
            if ($null -eq $line) { $ui[$stream.Task] = $null; break }
            Add-LogLine $ui $line
            $ui[$stream.Task] = $ui.Process.($stream.Reader).ReadLineAsync()
        }
    }
    return (-not $ui.OutTask) -and (-not $ui.ErrTask)
}


function Step-Run($ui, $form, $DoneText, $FailText) {
    <# Шаг таймера: забрать вывод; когда процесс закончился — итог по коду выхода, «Закрыть» открыта. Вернуть $true на
       последнем шаге (процесс закончился, итог показан). #>
    if (-not ((Read-ChildOutput $ui) -and $ui.Process.HasExited)) { return $false }
    $ui.Timer.Stop()
    $ui.Process.WaitForExit()
    $ui.Running = $false
    $ui.Ok = $ui.Process.ExitCode -eq 0
    $ui.Progress.Visible = $false
    if ($ui.Ok) {
        $ui.Status.Text = $DoneText
    } else {
        $ui.Status.Text = $FailText
        Add-LogLine $ui ''
        Add-LogLine $ui "Журнал: $($ui.LogFile)"
    }
    $ui.Close.Enabled = $true
    $form.AcceptButton = $ui.Close
    return $true
}

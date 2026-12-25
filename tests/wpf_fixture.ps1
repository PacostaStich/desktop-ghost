param(
  [Parameter(Mandatory = $true)][string]$Title,
  [Parameter(Mandatory = $true)][string]$StateFile
)

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase

$win = New-Object System.Windows.Window
$win.Title = $Title
$win.Width = 360
$win.Height = 220
$win.Left = 520
$win.Top = 80
$win.ShowActivated = $false
$win.ShowInTaskbar = $true

$sp = New-Object System.Windows.Controls.StackPanel
$sp.Margin = New-Object System.Windows.Thickness(16)

$btn = New-Object System.Windows.Controls.Button
$btn.Content = 'Run Action'
$btn.Height = 32
$btn.Margin = New-Object System.Windows.Thickness(0, 0, 0, 8)
[System.Windows.Automation.AutomationProperties]::SetAutomationId($btn, 'TestButton')

$chk = New-Object System.Windows.Controls.CheckBox
$chk.Content = 'Enable Option'
$chk.Margin = New-Object System.Windows.Thickness(0, 0, 0, 8)
[System.Windows.Automation.AutomationProperties]::SetAutomationId($chk, 'TestCheckBox')

$txt = New-Object System.Windows.Controls.TextBox
$txt.Height = 26
[System.Windows.Automation.AutomationProperties]::SetAutomationId($txt, 'TestTextBox')

[void]$sp.Children.Add($btn)
[void]$sp.Children.Add($chk)
[void]$sp.Children.Add($txt)
$win.Content = $sp

$script:buttonClicks = 0

function Save-State {
  $helper = New-Object System.Windows.Interop.WindowInteropHelper($win)
  $state = [ordered]@{
    ready = $true
    hwnd = [long]$helper.Handle.ToInt64()
    button_clicks = $script:buttonClicks
    checkbox_checked = [bool]($chk.IsChecked -eq $true)
    textbox_text = [string]$txt.Text
  }
  $json = $state | ConvertTo-Json -Depth 4 -Compress
  $tmp = "$StateFile.tmp"
  [System.IO.File]::WriteAllText($tmp, $json, [System.Text.Encoding]::UTF8)
  if ([System.IO.File]::Exists($StateFile)) {
    [System.IO.File]::Replace($tmp, $StateFile, [NullString]::Value)
  } else {
    [System.IO.File]::Move($tmp, $StateFile)
  }
}

$btn.Add_Click({
  $script:buttonClicks++
  Save-State
})

$chk.Add_Checked({
  Save-State
})

$chk.Add_Unchecked({
  Save-State
})

$txt.Add_TextChanged({
  Save-State
})

$win.Add_ContentRendered({
  Save-State
})

$app = New-Object System.Windows.Application
[void]$app.Run($win)

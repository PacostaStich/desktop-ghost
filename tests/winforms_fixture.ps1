param(
  [Parameter(Mandatory = $true)][string]$Title,
  [Parameter(Mandatory = $true)][string]$StateFile
)

$ErrorActionPreference = 'Stop'

Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @"
using System;
using System.Windows.Forms;

public class SilentForm : Form {
    protected override bool ShowWithoutActivation {
        get { return true; }
    }
}

public class KeyTextBox : TextBox {
    public int LastKeyDownVk { get; private set; }
    public int KeyDownEvents { get; private set; }
    public event EventHandler KeyDownRecorded;

    protected override void WndProc(ref Message m) {
        const int WM_KEYDOWN = 0x0100;
        if (m.Msg == WM_KEYDOWN) {
            LastKeyDownVk = m.WParam.ToInt32();
            KeyDownEvents++;
            var handler = KeyDownRecorded;
            if (handler != null) {
                handler(this, EventArgs.Empty);
            }
        }
        base.WndProc(ref m);
    }
}

public class WheelPanel : Panel {
    public int LastWheelDelta { get; private set; }
    public int WheelEvents { get; private set; }
    public event EventHandler WheelRecorded;

    protected override void WndProc(ref Message m) {
        const int WM_MOUSEWHEEL = 0x020A;
        if (m.Msg == WM_MOUSEWHEEL) {
            short delta = (short)((m.WParam.ToInt64() >> 16) & 0xFFFF);
            LastWheelDelta = delta;
            WheelEvents++;
            var handler = WheelRecorded;
            if (handler != null) {
                handler(this, EventArgs.Empty);
            }
            return;
        }
        base.WndProc(ref m);
    }
}
"@

$form = New-Object SilentForm
$form.Text = $Title
$form.Width = 420
$form.Height = 280
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$form.Location = New-Object System.Drawing.Point(80, 80)
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedToolWindow
$form.ShowInTaskbar = $true

$btn = New-Object System.Windows.Forms.Button
$btn.Name = 'TestButton'
$btn.Text = 'Run Action'
$btn.Left = 20
$btn.Top = 20
$btn.Width = 140
$btn.Height = 36

$chk = New-Object System.Windows.Forms.CheckBox
$chk.Name = 'TestCheckBox'
$chk.Text = 'Enable Option'
$chk.Left = 180
$chk.Top = 26
$chk.Width = 180
$chk.Height = 24

$txt = New-Object KeyTextBox
$txt.Name = 'TestTextBox'
$txt.Left = 20
$txt.Top = 76
$txt.Width = 340
$txt.Height = 24

$panel = New-Object WheelPanel
$panel.Name = 'TestWheelPanel'
$panel.Left = 20
$panel.Top = 120
$panel.Width = 340
$panel.Height = 80
$panel.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle

$form.Controls.Add($btn)
$form.Controls.Add($chk)
$form.Controls.Add($txt)
$form.Controls.Add($panel)

$script:buttonClicks = 0

function Save-State {
  $state = [ordered]@{
    ready = $true
    hwnd = [long]$form.Handle.ToInt64()
    button_hwnd = [long]$btn.Handle.ToInt64()
    checkbox_hwnd = [long]$chk.Handle.ToInt64()
    textbox_hwnd = [long]$txt.Handle.ToInt64()
    panel_hwnd = [long]$panel.Handle.ToInt64()
    button_center = @{
      x = [int]($btn.Left + $btn.Width / 2)
      y = [int]($btn.Top + $btn.Height / 2)
    }
    textbox_center = @{
      x = [int]($txt.Left + $txt.Width / 2)
      y = [int]($txt.Top + $txt.Height / 2)
    }
    panel_center = @{
      x = [int]($panel.Left + $panel.Width / 2)
      y = [int]($panel.Top + $panel.Height / 2)
    }
    button_clicks = $script:buttonClicks
    checkbox_checked = [bool]$chk.Checked
    textbox_text = [string]$txt.Text
    wheel_events = [int]$panel.WheelEvents
    last_wheel_delta = [int]$panel.LastWheelDelta
    key_down_events = [int]$txt.KeyDownEvents
    last_key_down_vk = [int]$txt.LastKeyDownVk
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

$chk.Add_CheckedChanged({
  Save-State
})

$txt.Add_TextChanged({
  Save-State
})

$txt.add_KeyDownRecorded({
  Save-State
})

$panel.add_WheelRecorded({
  Save-State
})

$form.Add_Shown({
  Save-State
})

[System.Windows.Forms.Application]::Run($form)

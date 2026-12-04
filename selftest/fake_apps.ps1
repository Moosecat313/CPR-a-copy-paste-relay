# Three fake windows (source, target, and a generic chat) used to test the relay without touching real apps.
# Controls are added in the same order the UIA tree should list them (top to bottom).
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) "logs_selftest"
New-Item -ItemType Directory -Force $dir | Out-Null
function New-Ctl($form, $type, $name, $text, $x, $y, $w, $h) {
  $c = New-Object $type; $c.Text = $text; $c.AccessibleName = $name; $c.Location = New-Object Drawing.Point($x,$y); $c.Size = New-Object Drawing.Size($w,$h)
  $form.Controls.Add($c); return $c
}
$script:step = 1; $script:rep = 1
# ---------------- fake source (label + Copy button)
$f1 = New-Object Windows.Forms.Form; $f1.Text = "RelayFake-Source"; $f1.Size = New-Object Drawing.Size(520,330); $f1.StartPosition = "Manual"; $f1.Location = New-Object Drawing.Point(200,150)
$copyMsg1 = New-Ctl $f1 Windows.Forms.Button "Copy message" "Copy message" 400 20 80 30
$lblW = New-Ctl $f1 Windows.Forms.Label "Writing" "Writing" 10 100 100 25
$copyW = New-Ctl $f1 Windows.Forms.Button "Copy" "Copy" 400 100 80 30
$stop1 = New-Ctl $f1 Windows.Forms.Button "Stop streaming" "Stop streaming" 10 190 150 30; $stop1.Visible = $false
$tb1 = New-Ctl $f1 Windows.Forms.TextBox "Message" "" 10 230 480 50 ; $tb1.Multiline = $true
$copyW.Add_Click({ [Windows.Forms.Clipboard]::SetText("Step $($script:step)A - selftest prompt`r`nline two of the prompt.") })
$t1 = New-Object Windows.Forms.Timer; $t1.Interval = 3000
$t1.Add_Tick({ $t1.Stop(); $stop1.Visible = $false; $script:step++ })
$tb1.Add_KeyDown({ if ($_.KeyCode -eq "Enter") { $_.SuppressKeyPress = $true; [IO.File]::AppendAllText("$dir\source_received.txt", $tb1.Text + "`n=====`n"); $tb1.Text = ""; $stop1.Visible = $true; $t1.Start() } })
# ---------------- fake target (last Copy button after the user message)
$f2 = New-Object Windows.Forms.Form; $f2.Text = "RelayFake-Target"; $f2.Size = New-Object Drawing.Size(520,330); $f2.StartPosition = "Manual"; $f2.Location = New-Object Drawing.Point(760,150)
$copyMsg2 = New-Ctl $f2 Windows.Forms.Button "Copy message" "Copy message" 400 20 80 30
$worked = New-Ctl $f2 Windows.Forms.Button "Worked for 0m 4s" "Worked for 0m 4s" 10 60 150 30
$copyR = New-Ctl $f2 Windows.Forms.Button "Copy" "Copy" 10 100 80 30
$stop2 = New-Ctl $f2 Windows.Forms.Button "Stop" "Stop" 10 160 100 30; $stop2.Visible = $false
$ban = New-Ctl $f2 Windows.Forms.Label "You've hit your usage limit. Upgrade your plan or add credits to continue, or try again later." "You've hit your usage limit. Upgrade your plan or add credits to continue, or try again later." 10 195 480 25; $ban.Visible = $false
$tb2 = New-Ctl $f2 Windows.Forms.TextBox "Prompt" "" 10 230 480 50; $tb2.Multiline = $true
$copyR.Add_Click({ [Windows.Forms.Clipboard]::SetText("Final report $($script:rep): step done, all tests passed.") })
$t2 = New-Object Windows.Forms.Timer; $t2.Interval = 6000
$t2.Add_Tick({ $t2.Stop(); $stop2.Visible = $false; $script:rep++ })
$tb2.Add_KeyDown({ if ($_.KeyCode -eq "Enter") { $_.SuppressKeyPress = $true; [IO.File]::AppendAllText("$dir\target_received.txt", $tb2.Text + "`n=====`n"); $tb2.Text = ""; $stop2.Visible = $true; $t2.Start() } })
# ---------------- fake generic chat (Label = last message text; echoes a reply 1.5 s after Enter)
$f3 = New-Object Windows.Forms.Form; $f3.Text = "RelayFake-Chat"; $f3.Size = New-Object Drawing.Size(520,330); $f3.StartPosition = "Manual"; $f3.Location = New-Object Drawing.Point(480,520)
$msg = New-Ctl $f3 Windows.Forms.Label "Hello, this is the first message from the generic chat window, long enough to count." "" 10 20 480 60
$msg.Text = "Hello, this is the first message from the generic chat window, long enough to count."; $msg.AccessibleName = $msg.Text
$tb3 = New-Ctl $f3 Windows.Forms.TextBox "Message" "" 10 230 480 50; $tb3.Multiline = $true
$script:echo = ""
$t3 = New-Object Windows.Forms.Timer; $t3.Interval = 1500
$t3.Add_Tick({ $t3.Stop(); $msg.Text = "Echo reply: " + $script:echo; $msg.AccessibleName = $msg.Text })
$tb3.Add_KeyDown({ if ($_.KeyCode -eq "Enter") { $_.SuppressKeyPress = $true; $script:echo = ($tb3.Text -replace "\s+"," ").Trim(); [IO.File]::AppendAllText("$dir\chat_received.txt", $tb3.Text + "`n=====`n"); $tb3.Text = ""; $t3.Start() } })
$poll = New-Object Windows.Forms.Timer; $poll.Interval = 400
$poll.Add_Tick({ $ban.Visible = (Test-Path "$dir\banner.flag"); if (Test-Path "$dir\chat_say.txt") { $msg.Text = [IO.File]::ReadAllText("$dir\chat_say.txt").Trim(); $msg.AccessibleName = $msg.Text; Remove-Item "$dir\chat_say.txt" }; if (Test-Path "$dir\quit.flag") { [Windows.Forms.Application]::Exit() } })
$poll.Start()
$f1.Show(); $f2.Show(); $f3.Show()
[Windows.Forms.Application]::Run($f1)

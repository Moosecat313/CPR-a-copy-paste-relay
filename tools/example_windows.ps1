# Two example windows for screenshots (no real app): "Example chat app" with a reply and a message box, and
# "Example target app" with two text boxes, so CPR's discovery has to ask which one it should type into.
# Close them with the window's close button. Nothing here reads or sends anything.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function New-Ctl($form, $type, $name, $text, $x, $y, $w, $h) {
  $c = New-Object $type; $c.Text = $text; $c.AccessibleName = $name; $c.Location = New-Object Drawing.Point($x,$y); $c.Size = New-Object Drawing.Size($w,$h)
  $form.Controls.Add($c); return $c
}
$f1 = New-Object Windows.Forms.Form; $f1.Text = "Example chat app"; $f1.Size = New-Object Drawing.Size(460,300); $f1.StartPosition = "Manual"; $f1.Location = New-Object Drawing.Point(40,60)
$m = New-Ctl $f1 Windows.Forms.Label "Here is the example reply that CPR would forward to the other window." "Here is the example reply that CPR would forward to the other window." 10 20 420 60
$tb1 = New-Ctl $f1 Windows.Forms.TextBox "Message" "" 10 200 420 40; $tb1.Multiline = $true
$f2 = New-Object Windows.Forms.Form; $f2.Text = "Example target app"; $f2.Size = New-Object Drawing.Size(460,300); $f2.StartPosition = "Manual"; $f2.Location = New-Object Drawing.Point(520,60)
$sr = New-Ctl $f2 Windows.Forms.TextBox "Search" "" 10 20 420 28
$r2 = New-Ctl $f2 Windows.Forms.Label "Example answer." "Example answer." 10 70 420 40
$tb2 = New-Ctl $f2 Windows.Forms.TextBox "Prompt" "" 10 200 420 40; $tb2.Multiline = $true
$f1.Show(); [Windows.Forms.Application]::Run($f2)

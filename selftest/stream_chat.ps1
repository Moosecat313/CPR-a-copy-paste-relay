# Self-made streaming chat window for CPR's selftest (fake; no real app): a decoy Search box at the top, the reply
# streamed in small chunks with a pause in the middle, a Stop button while it streams, and the composer at the bottom.
param([string]$Dir = "$PSScriptRoot\..\logs_selftest", [string]$Title = "RelayFake-Stream")
Add-Type -AssemblyName System.Windows.Forms
New-Item -ItemType Directory -Force $Dir | Out-Null
$script:running = $false
$script:chunks = @()
$script:i = 0
$script:next = [datetime]::Now
$script:rng = New-Object System.Random(7)
$form = New-Object Windows.Forms.Form
$form.Text = $Title
$form.Size = New-Object System.Drawing.Size(560,420)
$form.StartPosition = [Windows.Forms.FormStartPosition]::Manual
$form.Location = New-Object System.Drawing.Point(700,80)
$tbSearch = New-Object Windows.Forms.TextBox
$tbSearch.Name = "Search"
$tbSearch.AccessibleName = "Search"
$tbSearch.Location = New-Object System.Drawing.Point(10,10)
$tbSearch.Size = New-Object System.Drawing.Size(200,24)
$lblReply = New-Object Windows.Forms.Label
$lblReply.Name = "reply"
$lblReply.AccessibleName = "reply"
$lblReply.Location = New-Object System.Drawing.Point(10,50)
$lblReply.Size = New-Object System.Drawing.Size(520,200)
$lblReply.AutoSize = $false
$lblReply.Text = ""
$lblReply.Add_TextChanged({ $lblReply.AccessibleName = $lblReply.Text })
$btnStop = New-Object Windows.Forms.Button
$btnStop.Name = "Stop generating"
$btnStop.AccessibleName = "Stop generating"
$btnStop.Text = "Stop generating"
$btnStop.Location = New-Object System.Drawing.Point(10,260)
$btnStop.Size = New-Object System.Drawing.Size(150,28)
$btnStop.Visible = $false
$tbMsg = New-Object Windows.Forms.TextBox
$tbMsg.Name = "Message"
$tbMsg.AccessibleName = "Message"
$tbMsg.Location = New-Object System.Drawing.Point(10,330)
$tbMsg.Size = New-Object System.Drawing.Size(520,40)
$tbMsg.Multiline = $true
$tbMsg.Add_KeyDown({
  param($s,$e)
  if ($e.KeyCode -eq [Windows.Forms.Keys]::Enter) {
    $e.SuppressKeyPress = $true
    [System.IO.File]::AppendAllText("$Dir\stream_received.txt", $tbMsg.Text + "`n=====`n")
    $tbMsg.Clear()
  }
})
$form.Controls.AddRange(@($tbSearch,$lblReply,$btnStop,$tbMsg))
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 200
$timer.Add_Tick({
  $now = [datetime]::Now
  $goFile = "$Dir\stream_go.txt"
  if ((Test-Path $goFile) -and -not $script:running) {
    $text = [System.IO.File]::ReadAllText($goFile, [System.Text.Encoding]::UTF8)
    Remove-Item $goFile -Force
    $script:chunks = @()
    $pos = 0
    while ($pos -lt $text.Length) {
      $len = $script:rng.Next(3, 10)
      $script:chunks += $text.Substring($pos, [Math]::Min($len, $text.Length - $pos))
      $pos += $len
    }
    $lblReply.Text = ""
    $btnStop.Visible = $true
    $script:i = 0
    $script:running = $true
    $script:next = $now
  }
  if ($script:running -and $now -ge $script:next) {
    $lblReply.Text += $script:chunks[$script:i]
    $mid = [int]($script:chunks.Count / 2)
    if ($script:i -eq $mid) {
      $pauseFile = "$Dir\stream_pause_ms.txt"
      $delay = if (Test-Path $pauseFile) { [int](Get-Content $pauseFile -Raw) } else { 1200 }
    } else {
      $delay = $script:rng.Next(80, 401)
    }
    $script:next = $now.AddMilliseconds($delay)
    $script:i++
    if ($script:i -ge $script:chunks.Count) {
      $script:running = $false
      $btnStop.Visible = $false
      [System.IO.File]::WriteAllText("$Dir\stream_done.txt", $lblReply.Text, [System.Text.Encoding]::UTF8)
    }
  }
  if (Test-Path "$Dir\quit.flag") { $form.Close() }
})
$timer.Start()
[Windows.Forms.Application]::Run($form)

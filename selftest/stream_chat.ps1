# Self-made streaming chat window for selftest (fake; no real app): decoy Search box at top, reply
# streamed in small chunks with a pause in the middle, Stop button while streaming, composer at bottom.
param([string]$Dir = "$PSScriptRoot\..\logs_selftest", [string]$Title = "RelayFake-Stream",
      [int]$AutoReplyMs = -1, [switch]$Paint)
Add-Type -AssemblyName System.Windows.Forms
New-Item -ItemType Directory -Force $Dir | Out-Null
$script:running = $false
$script:chunks = @()
$script:i = 0
$script:next = [datetime]::Now
$script:rng = New-Object System.Random(7)
$script:reply = ""
$script:n = 0
$script:pending = $null
$script:replyAt = [datetime]::MaxValue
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
# Set-Reply: update reply text; paint mode draws pixels, otherwise sets label text
function Set-Reply([string]$t) {
  $script:reply = $t
  if ($Paint) { $pnl.Invalidate() } else { $lblReply.Text = $t }
}
if ($Paint) {
  $pnl = New-Object Windows.Forms.Panel
  $pnl.Name = "reply area"
  $pnl.AccessibleName = "reply area"
  $pnl.Location = New-Object System.Drawing.Point(10,50)
  $pnl.Size = New-Object System.Drawing.Size(520,200)
  $pnl.BackColor = [System.Drawing.Color]::White
  $pnl.Add_Paint({
    param($s,$e)
    $font = New-Object System.Drawing.Font("Segoe UI", 11)
    $e.Graphics.DrawString($script:reply, $font, [System.Drawing.Brushes]::Black,
      [System.Drawing.RectangleF](New-Object System.Drawing.RectangleF(4, 4, 512, 192)))
    $font.Dispose()
  })
  $pnl.GetType().GetProperty("DoubleBuffered",
    [Reflection.BindingFlags]"NonPublic,Instance").SetValue($pnl, $true, $null)
}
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
    if ($AutoReplyMs -ge 0) {
      $script:n++
      Set-Reply $tbMsg.Text
      $script:pending = "Reply $($script:n) from $Title. This answer arrived quickly and in one piece. END-OF-REPLY"
      $script:replyAt = [datetime]::Now.AddMilliseconds($AutoReplyMs)
    }
    $tbMsg.Clear()
  }
})
if ($Paint) {
  $form.Controls.AddRange(@($tbSearch,$pnl,$btnStop,$tbMsg))
} else {
  $form.Controls.AddRange(@($tbSearch,$lblReply,$btnStop,$tbMsg))
}
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 200
$timer.Add_Tick({
  $now = [datetime]::Now
  # Auto-reply timer
  if ($script:pending -and $now -ge $script:replyAt) {
    Set-Reply $script:pending
    [System.IO.File]::AppendAllText("$Dir\autoreply_sent.txt", $script:pending + "`n=====`n")
    $script:pending = $null
  }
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
    Set-Reply ""
    $btnStop.Visible = $true
    $script:i = 0
    $script:running = $true
    $script:next = $now
  }
  if ($script:running -and $now -ge $script:next) {
    Set-Reply ($script:reply + $script:chunks[$script:i])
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
      [System.IO.File]::WriteAllText("$Dir\stream_done.txt", $script:reply, [System.Text.Encoding]::UTF8)
    }
  }
  if (Test-Path "$Dir\quit.flag") { $form.Close() }
})
$timer.Start()
[Windows.Forms.Application]::Run($form)

# The installer or the uninstaller pressed through as a person does, a picture of every screen that changed. drive_setup.ps1 <exe> <picture name> <minutes>
param($Exe, $Name, $Minutes = 8)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
New-Item -ItemType Directory -Force shots | Out-Null
$sh, $n, $was, $end = (New-Object -ComObject WScript.Shell), 0, '', (Get-Date).AddMinutes($Minutes)
function Shot {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0, 0, 0, 0, $i.Size)
  $m = New-Object IO.MemoryStream; $i.Save($m, 'Png'); $h = (Get-FileHash -InputStream ([IO.MemoryStream]$m.ToArray())).Hash
  if ($h -ne $script:was -and $script:n -lt 40) { $script:was = $h; $script:n++; [IO.File]::WriteAllBytes("$PWD\shots\$Name-{0:00}.png" -f $script:n, $m.ToArray()) }
}
# ...its own windows by their program, never by a title: the first one's named no Taskuary
function Up { Get-Process | Where-Object { $_.ProcessName -match '^(TaskuarySetup|_?unins|_iu)' -and $_.MainWindowHandle -ne 0 } | Select-Object -First 1 }
Start-Process $Exe
$seen, $titles = $false, @()
while ((Get-Date) -lt $end) {
  Start-Sleep 2; Shot
  if ($w = Up) {
    if ($titles -notcontains $w.MainWindowTitle) { $titles += $w.MainWindowTitle; "window: $($w.MainWindowTitle)" }
    $seen = $true; if ($sh.AppActivate($w.Id)) { Start-Sleep 1; Shot; $sh.SendKeys($(if ($Name -eq 'uninstall' -and -not $yes) { '%y' } else { '{ENTER}' })); $yes = $true }          # ...a yes-or-no box opens on No
  }
  elseif ($seen) { Start-Sleep 4; if (-not (Up)) { "$Name went through, $n pictures"; exit 0 } }
}
Shot; throw "$Name was still open after $Minutes minutes"

# The installer or the uninstaller pressed through as a person does, a picture of every screen that changed. drive_setup.ps1 <exe> <picture name> <window title> <minutes>
param($Exe, $Name, $Title, $Minutes = 12)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
New-Item -ItemType Directory -Force shots | Out-Null
$sh, $n, $was, $end = (New-Object -ComObject WScript.Shell), 0, '', (Get-Date).AddMinutes($Minutes)
function Shot {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0, 0, 0, 0, $i.Size)
  $m = New-Object IO.MemoryStream; $i.Save($m, 'Png'); $h = (Get-FileHash -InputStream ([IO.MemoryStream]$m.ToArray())).Hash
  if ($h -ne $script:was -and $script:n -lt 40) { $script:was = $h; $script:n++; [IO.File]::WriteAllBytes("$PWD\shots\$Name-{0:00}.png" -f $script:n, $m.ToArray()) }
}
function Up { @(Get-Process | Where-Object { $_.MainWindowTitle -like $Title }).Count }
Start-Process $Exe
$seen = $false
while ((Get-Date) -lt $end) {
  Start-Sleep 2; Shot
  if (Up) { $seen = $true; if ($sh.AppActivate((Get-Process | Where-Object { $_.MainWindowTitle -like $Title } | Select-Object -First 1).Id)) { Start-Sleep 1; Shot; $sh.SendKeys($(if ($Name -eq 'uninstall' -and $n -le 3) { '%y{ENTER}' } else { '{ENTER}' })) } }
  elseif ($seen) { Start-Sleep 4; if (-not (Up)) { "$Name went through, $n pictures"; exit 0 } }
}
Shot; throw "$Name was still open after $Minutes minutes"

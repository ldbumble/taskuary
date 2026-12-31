# The installer or the uninstaller pressed through as a person does, a picture of every screen that changed. drive_setup.ps1 <exe> <picture name> <minutes>
param($Exe, $Name, $Minutes = 8)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
New-Item -ItemType Directory -Force shots | Out-Null
$n, $was, $end = 0, '', (Get-Date).AddMinutes($Minutes)
function Shot {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($i).CopyFromScreen(0, 0, 0, 0, $i.Size)
  $m = New-Object IO.MemoryStream; $i.Save($m, 'Png'); $h = (Get-FileHash -InputStream ([IO.MemoryStream]$m.ToArray())).Hash
  if ($h -ne $script:was -and $script:n -lt 40) { $script:was = $h; $script:n++; [IO.File]::WriteAllBytes("$PWD\shots\$Name-{0:00}.png" -f $script:n, $m.ToArray()) }
}
# ...a new Windows' own welcome and Start menu stand over everything and take every key: put away, and the installer's buttons are pressed themselves
function Clear-Desk { Get-Process WWAHost, StartMenuExperienceHost, msedge, CloudExperienceHost* -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue }
$ui, $prop = [Windows.Automation.AutomationElement], [Windows.Automation.TreeScope]
function Wsl { foreach ($p in Get-CimInstance Win32_Process -Filter "Name='wsl.exe'") { $u = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"; "a Linux window: started by $($u.Name) $($u.CommandLine) at $($p.CreationDate)" } }          # whose is it? (2026-12-31)
function Windows-Up {          # its own windows by their program, never by a title: the first one's named no Taskuary
  $ids = @(Get-Process | Where-Object ProcessName -match '^(TaskuarySetup|_?unins|_iu)').Id
  @($ui::RootElement.FindAll('Children', [Windows.Automation.Condition]::TrueCondition) | Where-Object { $ids -contains $_.Current.ProcessId -and -not $_.Current.IsOffscreen })
}
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);'
Clear-Desk; Start-Process $Exe
$seen, $said = $false, @()
while ((Get-Date) -lt $end) {
  Start-Sleep 2; Shot
  if ($up = Windows-Up) {
    $seen = $true
    foreach ($w in $up) { foreach ($b in $w.FindAll('Descendants', [Windows.Automation.Condition]::TrueCondition)) {
      $c = $b.Current; if ($c.ClassName -notmatch 'Button$' -or -not $c.IsEnabled -or $c.IsOffscreen -or $c.Name.Replace('&', '') -notmatch '^(Next|Install|Finish|Uninstall|Yes|OK)\b') { continue }
      $line = "$($w.Current.Name): $($c.Name)"; if ($said -notcontains $line) { $said += $line; "pressed: $line" }
      Shot; [void][W.U]::PostMessage([IntPtr]$c.NativeWindowHandle, 0xF5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep 1; break          # BM_CLICK: the installer's buttons have no press of UI Automation's
    } }
  }
  elseif ($seen) { Start-Sleep 4; if (-not (Windows-Up)) {
    # ...an uninstaller still at work with nothing on screen reads as finished (0.5.1.59: his data went after its window had closed)
    if ($Name -eq 'uninstall' -and (Get-Process | Where-Object ProcessName -match '^(_?unins|_iu)')) { Shot; throw 'the uninstall went on with no window on screen' }
    Wsl; "$Name went through, $n pictures"; exit 0 } }
}
Shot; throw "$Name was still open after $Minutes minutes"

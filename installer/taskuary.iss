; TaskuarySetup.exe - the Windows download (the owner, 2026-11-02: "the download button on the website should be full installer").
; Build: TASKUARY_ONEDIR=1 pyinstaller taskuary.spec --distpath dist\onedir, then
;        iscc /DAppVersion=X.Y.Z.W installer\taskuary.iss   ->  dist\TaskuarySetup.exe
;
; For this user, in %LOCALAPPDATA%\Programs; for all users or in another folder only from the command line (/ALLUSERS, /DIR). THREE SCREENS, NOTHING TO
; DECIDE (the owner, 2026-12-30): Install, the bar, Open Taskuary - a folder, a shortcuts page and a page repeating both stood before the bar.
; Uninstalling removes everything Taskuary put on the computer, his data (~\.taskuary) too unless he unticks it; a quiet uninstall keeps the data. Updates run this same file quietly (taskuary/update.py) and never reach the uninstaller.

#ifndef AppVersion
  #define AppVersion "0.0.0.0"
#endif

[Setup]
; never change AppId: it is how an update finds the install it replaces
AppId={{6306b40a-3228-4273-8f53-a5c04956d201}
AppName=Taskuary
AppVersion={#AppVersion}
AppVerName=Taskuary {#AppVersion}
VersionInfoVersion={#AppVersion}
AppPublisher=Taskuary
AppPublisherURL=https://taskuary.com
AppSupportURL=https://github.com/ldbumble/taskuary/issues
DefaultDirName={autopf}\Taskuary
DefaultGroupName=Taskuary
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableWelcomePage=no
DisableReadyPage=yes
WizardImageFile=side.bmp
WizardSmallImageFile=logo.bmp
PrivilegesRequired=lowest
; ...and never a question about it: "for me or for all users" was the first thing a new person was asked (2026-12-30); an install made with /ALLUSERS keeps it
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=TaskuarySetup
SetupIconFile=..\assets\taskuary.ico
UninstallDisplayIcon={app}\Taskuary.exe
UninstallDisplayName=Taskuary
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Messages]
SetupWindowTitle=Install Taskuary
WelcomeLabel1=Install Taskuary
WelcomeLabel2=Your AI assistant for email, chat and tasks.%n%nIt takes a couple of minutes. Windows will ask for your permission once. Your AI then works in its own locked-down account, so it can't reach your passwords.
ClickNext=
FinishedHeadingLabel=Taskuary is ready
FinishedLabelNoIcons=Next, pick your AI and connect your email. Taskuary walks you through it.
FinishedLabel=Next, pick your AI and connect your email. Taskuary walks you through it.
ClickFinish=
WizardInstalling=Installing Taskuary
InstallingLabel=This takes a couple of minutes.
StatusExtractFiles=Copying files...
ConfirmUninstall=Remove %1 from this computer?
UninstalledAll=%1 is removed from this computer.

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; NEVER THE WORKING BUILD (2026-12-04: an update deleted {app}\_internal here, then could not lay the new one down, and the next start had no
; python312.dll). Only what a run that did not finish left: its half-laid staging folder, a build it had set aside.
Type: filesandordirs; Name: "{app}\_update"
Type: filesandordirs; Name: "{app}\_internal.old"
Type: files; Name: "{app}\Taskuary.exe.old"

[Files]
; laid beside the running build, never over it: SwapIn below checks it is whole, then swaps it in by renames. "No stale file from an
; older build is loaded" holds by the swap: the old _internal goes aside whole, the new one comes in whole.
Source: "..\dist\onedir\Taskuary\*"; DestDir: "{app}\_update"; Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallDelete]
; the swap moves the build out of the folder Inno Setup recorded it in, so the uninstaller is told where it lives
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\Taskuary.exe"
Type: filesandordirs; Name: "{app}\_update"
Type: filesandordirs; Name: "{app}\_internal.old"
Type: files; Name: "{app}\Taskuary.exe.old"

[Icons]
Name: "{autoprograms}\Taskuary"; Filename: "{app}\Taskuary.exe"
Name: "{autodesktop}\Taskuary"; Filename: "{app}\Taskuary.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Taskuary.exe"; Description: "Open Taskuary now"; Flags: nowait postinstall skipifsilent

[Code]
var
  SwapError: String;

{ EVERY Taskuary.exe THIS RUNS DRAWS NO SPLASH (the owner, 2026-12-21: "when you install and unisntall it flickers the app blue screen"): the
  wall's setup and the uninstall's steps are `Taskuary.exe -m ...`, and its bootloader puts its splash up before any of our code runs. Set in
  this process, every Exec and ShellExec after it inherits it - the wall's step only at the install, so the app it opens at its end has its
  splash; the whole uninstall. }
function SetEnvironmentVariable(Name, Value: String): Boolean; external 'SetEnvironmentVariableW@kernel32.dll stdcall';
function DropEnvironmentVariable(Name: String; NoValue: Cardinal): Boolean; external 'SetEnvironmentVariableW@kernel32.dll stdcall';

{ ONE WINDOW: Inno's own "are you sure" box comes before any page of ours can, and is left out only of a /SILENT run - so the uninstaller starts
  itself again as one, /ASKED, and its window below asks instead }
function Asked(): Boolean;
begin
  Result := ExpandConstant('{param:ASKED|0}') = '1';
end;

function InitializeUninstall(): Boolean;
var
  Code: Integer;
  Dat: String;
begin
  SetEnvironmentVariable('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', '1');
  Result := UninstallSilent;
  { ...once this one has let go of its record: started beside it, the second could not open unins000.dat and said "Cannot uninstall" (2026-12-30) }
  if not Result then begin
    Dat := ChangeFileExt(ExpandConstant('{uninstallexe}'), '.dat');
    Exec(ExpandConstant('{cmd}'), '/D /S /C "for /L %i in (1,1,60) do (2>nul (>>"' + Dat + '" (call )) && (start "" "' + ExpandConstant('{uninstallexe}') +
         '" /SILENT /NORESTART /ASKED=1 & exit) || ping -n 2 127.0.0.1 >nul)"', '', SW_HIDE, ewNoWait, Code);
  end;
end;

{ '' when the build in Dir can start: its Taskuary.exe, its Python DLL, and every file its list (installer/bundle_files.py) names. }
function BundleMissing(Dir: String): String;
var
  Names: TArrayOfString;
  F: TFindRec;
  I: Integer;
begin
  Result := '';
  if not FileExists(Dir + '\Taskuary.exe') then begin Result := 'Taskuary.exe'; exit; end;
  if not FindFirst(Dir + '\_internal\python3*.dll', F) then begin Result := '_internal\python3*.dll'; exit; end;
  FindClose(F);
  if not LoadStringsFromFile(Dir + '\_internal\taskuary-files.txt', Names) then begin Result := '_internal\taskuary-files.txt'; exit; end;
  for I := 0 to GetArrayLength(Names) - 1 do
    if (Trim(Names[I]) <> '') and not FileExists(Dir + '\' + Trim(Names[I])) then begin Result := Trim(Names[I]); exit; end;
end;

{ Swap the laid build in: the running one aside whole, the new one in whole - and on any refusal every rename undone, so the
  build that was there still runs. '' when it is in. }
function SwapIn(App: String): String;
var
  Staged: String;
  HadOld, HadExe: Boolean;
begin
  Staged := App + '\_update';
  Result := BundleMissing(Staged);
  if Result <> '' then begin Result := 'the new build is incomplete (' + Result + ' missing)'; exit; end;
  HadOld := DirExists(App + '\_internal');
  if HadOld and not RenameFile(App + '\_internal', App + '\_internal.old') then begin
    Result := 'the running build could not be set aside - a program still holds it'; exit; end;
  if not RenameFile(Staged + '\_internal', App + '\_internal') then begin
    if HadOld then RenameFile(App + '\_internal.old', App + '\_internal');
    Result := 'the new build could not be moved in'; exit; end;
  HadExe := FileExists(App + '\Taskuary.exe');
  if HadExe and not RenameFile(App + '\Taskuary.exe', App + '\Taskuary.exe.old') then begin
    RenameFile(App + '\_internal', Staged + '\_internal');
    if HadOld then RenameFile(App + '\_internal.old', App + '\_internal');
    Result := 'Taskuary.exe could not be set aside - a program still holds it'; exit; end;
  if not RenameFile(Staged + '\Taskuary.exe', App + '\Taskuary.exe') then begin
    if HadExe then RenameFile(App + '\Taskuary.exe.old', App + '\Taskuary.exe');
    RenameFile(App + '\_internal', Staged + '\_internal');
    if HadOld then RenameFile(App + '\_internal.old', App + '\_internal');
    Result := 'the new Taskuary.exe could not be moved in'; exit; end;
  { the swap is done: what was set aside goes; anything still held stays to be cleared by the next install's [InstallDelete] }
  DelTree(App + '\_internal.old', True, True, True);
  DeleteFile(App + '\Taskuary.exe.old');
  DelTree(Staged, True, True, True);
end;

{ THE WALL AROUND THE AGENTS, SET UP AT THE INSTALL (the owner, 2026-12-06: "will you add the admin press in the install of setupTaskuary.exe of
  course?"): the in-app Set up press's own code (taskuary/sandboxsetup.py main -> set_up), run by the build just swapped in. As HIM
  (ExecAsOriginalUser, never as Setup's own elevated account on an install for all users - which may be another admin's): it seals the wall's
  key for his account, then asks Windows for the one admin yes for the agents' user (sandboxsetup._elevate: ShellExecuteEx, verb runas). It
  asks nothing where the wall is up already; on an update he pressed it asks too (the owner, 2026-12-07: "when you update it should show it
  while updating of course") - quiet means no wizard pages, never no wall. A declined prompt leaves the install whole, and the app asks at the
  first agent start. Here, after the swap, not in [Run]: there the step could run before the build it starts is in place. }
{ WHAT IT DOES, ON THE BAR (the owner, 2026-12-21: "why does it show fully installed with the progress bar then says sandbox. Include that in
  progress. Need to tell and show user what you are doing"): the step says each part as a line (taskuary/sandboxsetup.py main) - `step <words>`
  for the status, `progress <done> <of> <folder>` moving the bar folder by folder, the folder it is on under it. }
procedure WallSaid(const S: String; const Error, FirstLine: Boolean);
var
  Rest, Total, At: String;
  P, D, T: Integer;
  G: TNewProgressBar;
begin
  Log('Taskuary wall: ' + S);
  if WizardSilent then exit;
  G := WizardForm.ProgressGauge;
  if Copy(S, 1, 5) = 'step ' then begin
    G.Style := npbstMarquee;
    WizardForm.StatusLabel.Caption := Copy(S, 6, MaxInt) + '...';
    WizardForm.FilenameLabel.Caption := '';
  end else if Copy(S, 1, 9) = 'progress ' then begin
    Rest := Copy(S, 10, MaxInt);
    P := Pos(' ', Rest); D := StrToIntDef(Copy(Rest, 1, P - 1), 0); Rest := Copy(Rest, P + 1, MaxInt);
    P := Pos(' ', Rest);
    if P = 0 then begin Total := Rest; At := ''; end else begin Total := Copy(Rest, 1, P - 1); At := Copy(Rest, P + 1, MaxInt); end;
    T := StrToIntDef(Total, 0);
    if T > 0 then begin
      G.Style := npbstNormal;
      G.Position := G.Min + Round((G.Max - G.Min) * (D / T));
      WizardForm.StatusLabel.Caption := 'Keeping your private folders private (' + IntToStr(D) + ' of ' + IntToStr(T) + ')...';
      WizardForm.FilenameLabel.Caption := At;
    end;
  end;
end;

procedure SetUpWall(App: String);
var
  Code: Integer;
  Ok: Boolean;
begin
  if not WizardSilent then begin
    WizardForm.StatusLabel.Caption := 'Windows is asking for your permission - press Yes...';
    WizardForm.FilenameLabel.Caption := '';
    { moving, never empty: a full bar that went back to nothing and stayed there read as frozen (2026-12-31) }
    WizardForm.ProgressGauge.Style := npbstMarquee;
  end;
  { as him: a per-user install runs as him already, and there his own lines can be read; an install for all users runs it as the user who
    started Setup, without its lines }
  SetEnvironmentVariable('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', '1');
  if IsAdminInstallMode then Ok := ExecAsOriginalUser(App + '\Taskuary.exe', '-m taskuary.sandboxsetup', App, SW_HIDE, ewWaitUntilTerminated, Code)
  else Ok := ExecAndLogOutput(App + '\Taskuary.exe', '-m taskuary.sandboxsetup', App, SW_HIDE, ewWaitUntilTerminated, Code, @WallSaid);
  DropEnvironmentVariable('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', 0);
  if Ok then Log('Taskuary: the wall''s setup ran (' + IntToStr(Code) + ')')
  else Log('Taskuary: the wall''s setup did not start - ' + SysErrorMessage(Code) + '; the app asks at the first agent start');
  if not WizardSilent then begin WizardForm.ProgressGauge.Style := npbstNormal; WizardForm.ProgressGauge.Position := WizardForm.ProgressGauge.Max; end;
end;

{ the shortcut is made without a page to ask it on, and no file name flies past under the bar }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := PageID = wpSelectTasks;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpWelcome then WizardForm.NextButton.Caption := 'Install';
  if CurPageID = wpInstalling then WizardForm.FilenameLabel.Visible := False;
  if CurPageID = wpFinished then WizardForm.NextButton.Left := WizardForm.CancelButton.Left;     { no Cancel there: no hole beside it }
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then exit;
  SwapError := SwapIn(ExpandConstant('{app}'));
  if SwapError = '' then begin Log('Taskuary: the new build is in place'); SetUpWall(ExpandConstant('{app}')); end
  else begin
    Log('Taskuary: NOT INSTALLED - ' + SwapError + '; the build that was there is unchanged');
    SuppressibleMsgBox('Taskuary was not updated: ' + SwapError + '. The version that was installed is unchanged - close every ' +
                       'Taskuary window and run the installer again.', mbError, MB_OK, IDOK);
  end;
end;

{ a swap that did not happen is the installer's failure to whoever ran it - the update helper reads this code and starts the old build }
function GetCustomSetupExitCode: Integer;
begin
  if SwapError <> '' then Result := 9 else Result := 0;
end;

{ UNINSTALL SAYS WHAT IT DID (a fresh-machine walk, 2026-12-21: it said every component was removed and left his data folder, the agents' Windows
  user and its ACEs, and hooks in his Claude that then blocked its Bash, Read and Write). Before the files go, the build still here takes back
  what it put outside its folder (taskuary/uninstall.py - the wall through one admin prompt); then his data goes only on his yes. }
var
  DataGone: Boolean;

{ EVERYTHING ON ONE WINDOW, AND EVERYTHING GOES (the owner, 2026-12-30: "why is this popup not on the unisntaller??" - "just make unisntall remove
  everything like a normal company"): the data choice was a box over a frozen bar, half way through. It is asked on the uninstaller's own first
  page, ticked, before anything is touched. A silent uninstall asks nothing and keeps the data, unless told /DELETEDATA=1. }
procedure InitializeUninstallProgressForm();
var
  Page: TNewNotebookPage;
  Words: TNewStaticText;
  Data: TNewCheckBox;
  Go: TNewButton;
  Was, Title, Under: String;
  WasOn: Boolean;
  WasResult: Integer;
begin
  DataGone := ExpandConstant('{param:DELETEDATA|0}') = '1';
  if not Asked() then exit;
  with UninstallProgressForm do begin
    Page := TNewNotebookPage.Create(UninstallProgressForm);
    Page.Notebook := InnerNotebook; Page.Parent := InnerNotebook; Page.Align := alClient;
    Words := TNewStaticText.Create(UninstallProgressForm);
    Words.Parent := Page; Words.AutoSize := False; Words.WordWrap := True;
    Words.Left := StatusLabel.Left; Words.Top := StatusLabel.Top; Words.Width := StatusLabel.Width; Words.Height := ScaleY(64);
    Words.Caption := 'Taskuary will be closed and removed from this computer. Windows will ask for your permission once.';
    Data := TNewCheckBox.Create(UninstallProgressForm);
    Data.Parent := Page; Data.Left := Words.Left; Data.Top := Words.Top + Words.Height + ScaleY(8); Data.Width := Words.Width; Data.Height := ScaleY(20);
    Data.Caption := 'Delete my Taskuary data too: tasks, connections, sign-ins and settings (can''t be undone)'; Data.Checked := True;
    Go := TNewButton.Create(UninstallProgressForm);
    Go.Parent := CancelButton.Parent; Go.Width := CancelButton.Width; Go.Height := CancelButton.Height; Go.Top := CancelButton.Top;
    Go.Left := CancelButton.Left - Go.Width - ScaleX(10); Go.Caption := 'Uninstall'; Go.ModalResult := mrOk; Go.Default := True;
    Title := PageNameLabel.Caption; Under := PageDescriptionLabel.Caption; Was := CancelButton.Caption; WasOn := CancelButton.Enabled; WasResult := CancelButton.ModalResult;
    PageNameLabel.Caption := 'Uninstall Taskuary'; PageDescriptionLabel.Caption := 'Choose what goes, then press Uninstall.';
    CancelButton.Enabled := True; CancelButton.ModalResult := mrCancel; InnerNotebook.ActivePage := Page; ActiveControl := Go;
    if ShowModal = mrCancel then Abort;
    DataGone := Data.Checked;
    Go.Visible := False; CancelButton.Caption := Was; CancelButton.Enabled := WasOn; CancelButton.ModalResult := WasResult;
    PageNameLabel.Caption := Title; PageDescriptionLabel.Caption := Under; InnerNotebook.ActivePage := InstallingPage;
  end;
end;

procedure CloseTaskuary();
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Taskuary.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

{ a folder a closing program still holds for a moment is asked for again, never left behind at the first refusal - by a program of its own
  first, so the window is drawn meanwhile (Exec keeps it alive, DelTree does not) }
procedure Gone(Dir: String);
var
  I, Code: Integer;
begin
  if DirExists(Dir) then Exec(ExpandConstant('{cmd}'), '/D /C rd /s /q "' + Dir + '"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  for I := 1 to 20 do begin
    if not DirExists(Dir) then exit;
    DelTree(Dir, True, True, True);
    if DirExists(Dir) then Sleep(500);
  end;
  Log('Taskuary: could not delete all of ' + Dir);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  Home, ArgsFile: String;
  WallArgs: AnsiString;
  Again: Boolean;
begin
  Home := ExpandConstant('{%USERPROFILE}');
  if CurUninstallStep = usUninstall then begin
    ArgsFile := ExpandConstant('{tmp}\wall-args.txt');
    UninstallProgressForm.StatusLabel.Caption := 'Closing Taskuary...';
    UninstallProgressForm.ProgressBar.Style := npbstMarquee;
    CloseTaskuary();
    if Exec(ExpandConstant('{app}\Taskuary.exe'), '-m taskuary.uninstall --wall-args "' + ArgsFile + '"', ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) then
      Log('Taskuary: hooks and PATH taken back (' + IntToStr(Code) + ')')
    else Log('Taskuary: the clean-up did not start - ' + SysErrorMessage(Code));
    { the agents' Windows user goes through ONE admin yes, asked from this window so Windows shows it in front (never from a hidden process,
      whose prompt only blinked in the taskbar while this waited for good - 2026-12-21) }
    if LoadStringFromFile(ArgsFile, WallArgs) and (Trim(String(WallArgs)) <> '') then repeat
      Again := False;
      UninstallProgressForm.StatusLabel.Caption := 'Removing Taskuary. If Windows asks for permission, press Yes...';
      if ShellExec('runas', ExpandConstant('{app}\Taskuary.exe'), Trim(String(WallArgs)), ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) then
        Log('Taskuary: the agents'' wall taken back (' + IntToStr(Code) + ')')
      else begin
        Log('Taskuary: the agents'' wall stays - ' + SysErrorMessage(Code));
        Code := -1;
      end;
      { only a No to Windows' own question leaves it, and that is asked again here - never a chore handed to him }
      if (Code <> 0) and Asked() then
        Again := MsgBox('One part of Taskuary is still on this computer: the locked-down account your AI worked in. Windows needs your permission to remove it.', mbConfirmation, MB_RETRYCANCEL) = IDRETRY;
    until not Again;
    { his data goes HERE, while the window stands: Inno closes it before usPostUninstall, and the data then went for seconds with nothing on
      screen, as if it were over (the clean-machine run of 0.5.1.59) }
    if DataGone then begin
      UninstallProgressForm.StatusLabel.Caption := 'Deleting your Taskuary data...';
      Gone(Home + '\.taskuary');
      Gone(Home + '\.taskuary-agent');
    end;
    UninstallProgressForm.ProgressBar.Style := npbstNormal;
  end;
  if (CurUninstallStep = usDone) and Asked() then MsgBox('Taskuary is removed from this computer.', mbInformation, MB_OK);
end;

; The installer owns only the launcher directory, never user game/build/save data.
; The release workflow passes /DAppVersion=<contents of VERSION>; the defaults only apply to local test builds.
#ifdef OfficialRelease
#ifndef AppVersion
#define AppVersion "0.0.0"
#endif
#define AppChannel "Stable - DirectX 12"
#else
#ifndef AppVersion
#define AppVersion "0.1.10"
#endif
#define AppChannel "experimental"
#endif

[Setup]
AppId=DisgaeaD2RecompLauncherWindows
AppName=Disgaea D2 Windows Launcher
AppVersion={#AppVersion}
AppVerName=Disgaea D2 Windows Launcher {#AppVersion} ({#AppChannel})
AppPublisher=LUUKASR1
AppPublisherURL=https://github.com/LUUKASR1/disgaea-d2-recomp-windows
AppSupportURL=https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues
DefaultDirName={localappdata}\Programs\DisgaeaD2Launcher
DefaultGroupName=Disgaea D2 Recomp
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=assets\launcher.ico
CloseApplications=no
RestartApplications=no
#ifdef OfficialRelease
InfoBeforeFile=official-installer-info.txt
#else
InfoBeforeFile=installer-info.txt
#endif
OutputDir=..\dist-installer
OutputBaseFilename=DisgaeaD2Launcher-Setup-Windows-x64
Compression=lzma2/fast
SolidCompression=yes
UninstallDisplayIcon={app}\DisgaeaD2Launcher.exe
VersionInfoVersion={#AppVersion}.0
VersionInfoDescription=Disgaea D2 Windows Launcher - {#AppChannel}

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
brazilianportuguese.DesktopShortcut=Criar atalho na área de trabalho
english.DesktopShortcut=Create a desktop shortcut
brazilianportuguese.Shortcuts=Atalhos:
english.Shortcuts=Shortcuts:
brazilianportuguese.CheckRuntimes=Verificando bibliotecas de execução do Windows...
english.CheckRuntimes=Checking Windows runtime libraries...
brazilianportuguese.OpenLauncher=Abrir DisgaeaD2Launcher
english.OpenLauncher=Open DisgaeaD2Launcher

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; GroupDescription: "{cm:Shortcuts}"; Flags: unchecked

[Files]
Source: "..\recomplauncher.json"; DestDir: "{app}"; Flags: ignoreversion
#ifdef OfficialRelease
Source: "..\dist\DisgaeaD2Launcher.exe"; DestDir: "{app}"; Flags: ignoreversion
#else
Source: "..\dist\DisgaeaD2Launcher\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{userprograms}\Disgaea D2 Recomp\DisgaeaD2Launcher"; Filename: "{app}\DisgaeaD2Launcher.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\DisgaeaD2Launcher"; Filename: "{app}\DisgaeaD2Launcher.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\DisgaeaD2Launcher.exe"; Parameters: "--runtime-setup"; StatusMsg: "{cm:CheckRuntimes}"; Flags: waituntilterminated
Filename: "{app}\DisgaeaD2Launcher.exe"; Description: "{cm:OpenLauncher}"; Flags: nowait postinstall skipifsilent

; No [UninstallDelete] or [InstallDelete] sections: LocalAppData game/build/save
; folders and arbitrary extra files in the launcher directory are preserved.

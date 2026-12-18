#define MyAppName "AutoBible AI"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "AutoBible AI"
#define MyAppExeName "AutoBibleAI.exe"

[Setup]
SetupIconFile=autobible_ai.ico
AppId={{A8F43E72-81A9-4F2D-9E65-AB2026121301}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AutoBible AI
DefaultGroupName=AutoBible AI
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=Output
OutputBaseFilename=AutoBibleAI-Setup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
DisableProgramGroupPage=yes

[Files]
Source: "..\..\dist\AutoBibleAI.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\AutoBible AI"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\AutoBible AI"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch AutoBible AI"; Flags: postinstall nowait skipifsilent


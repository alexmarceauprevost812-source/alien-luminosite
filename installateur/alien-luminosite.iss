; Installateur Windows d'Alien Luminosité (Inno Setup 6).
; Il s'installe pour l'utilisateur seulement : aucun mot de passe administrateur.
#define Version "1.3.0"

[Setup]
AppId={{8E1B6C0A-3A52-4B7E-9C1D-A11E4C0D1250}
AppName=Alien Luminosité
AppVersion={#Version}
AppPublisher=Alien Luminosité
AppPublisherURL=https://github.com/alexmarceauprevost812-source/alien-luminosite
DefaultDirName={autopf}\Alien Luminosite
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=AlienLuminosite-Installateur
SetupIconFile=..\logo.ico
UninstallDisplayIcon={app}\AlienLuminosite.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\AlienLuminosite\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Alien Luminosité"; Filename: "{app}\AlienLuminosite.exe"
Name: "{autodesktop}\Alien Luminosité"; Filename: "{app}\AlienLuminosite.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AlienLuminosite.exe"; Description: "{cm:LaunchProgram,Alien Luminosité}"; Flags: nowait postinstall skipifsilent

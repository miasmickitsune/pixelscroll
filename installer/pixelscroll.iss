; Inno Setup starter script. Build the PyInstaller onedir application first.
#define AppName "Pixelscroll"
#define AppVersion "0.6.5"
#define AppPublisher "Pixelscroll"
#define AppExeName "Pixelscroll.exe"

[Setup]
AppId={{A1B2C3D4-E5F6-47A8-9012-123456789001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\Pixelscroll
DefaultGroupName=Pixelscroll
OutputDir=..\release
OutputBaseFilename=Pixelscroll-Setup-{#AppVersion}
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=no
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\_internal\branding\pixelscroll-0.6.5.ico
SetupIconFile=..\assets\branding\pixelscroll.ico
WizardImageFile=..\assets\branding\installer-wizard.bmp
WizardSmallImageFile=..\assets\branding\installer-small.bmp

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\backend\dist\Pixelscroll\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Pixelscroll"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\_internal\branding\pixelscroll-0.6.5.ico"
Name: "{autodesktop}\Pixelscroll"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\_internal\branding\pixelscroll-0.6.5.ico"; Tasks: desktopicon


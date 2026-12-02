#define AppName "PlantillaPro Studio Beta"
#define AppVersion "1.1.0-beta.2"
#define AppExe "PlantillaProStudio.exe"

[Setup]
AppId=PlantillaProStudioBeta
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=PlantillaPro
AppPublisherURL=https://github.com/nikoG4/plantillapro-studio
AppUpdatesURL=https://github.com/nikoG4/plantillapro-studio/releases
DefaultDirName={localappdata}\Programs\PlantillaPro Studio Beta
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\artifacts
OutputBaseFilename=PlantillaProStudio-v{#AppVersion}-Setup-x64
SetupIconFile=..\assets\plantillapro_logo.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "..\dist\PlantillaProStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PlantillaPro Studio Beta"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{userdesktop}\PlantillaPro Studio Beta"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir PlantillaPro Studio"; Flags: nowait postinstall skipifsilent

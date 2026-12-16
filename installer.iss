[Setup]
AppName=FlashCopier
AppVersion=1.0
DefaultDirName={autopf}\FlashCopier
DefaultGroupName=FlashCopier
OutputDir=Output
OutputBaseFilename=FlashCopier_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el Escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "dist\FlashCopier.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\FlashCopier"; Filename: "{app}\FlashCopier.exe"
Name: "{autodesktop}\FlashCopier"; Filename: "{app}\FlashCopier.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\FlashCopier.exe"; Description: "Ejecutar FlashCopier ahora"; Flags: nowait postinstall skipifsilent

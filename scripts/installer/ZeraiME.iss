[Setup]
AppId=GalindG.ZeraiME
AppName=ZeraiME
AppVersion={#AppVersion}
AppPublisher=GalindG
AppPublisherURL=https://github.com/GalindG/ZeraiME
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\ZeraiME
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile={#Payload}\app\zeraime.ico
UninstallDisplayIcon={app}\versions\{#AppVersion}\app\zeraime.ico
OutputBaseFilename=ZeraiME-{#AppVersion}-Setup-x64
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[Files]
Source: "{#Payload}\*"; DestDir: "{app}\versions\{#AppVersion}"; Flags: ignoreversion recursesubdirs createallsubdirs
#sub AddAvatar
Source: "{#Payload}\app\resources\avatars\{#Avatar}\*"; DestDir: "{userappdata}\ZeraiME\Avatares\{#Avatar}"; Flags: recursesubdirs uninsneveruninstall onlyifdoesntexist; Check: ShouldInstallAvatar('{#Avatar}')
#endsub
#define Avatar "Zerai_Mini"
{#AddAvatar}
#define Avatar "ZeraiMiniBlanco"
{#AddAvatar}
#define Avatar "ZeraiMiniLavanda"
{#AddAvatar}
#define Avatar "ZeraiMiniNaranja"
{#AddAvatar}
#define Avatar "ZeraiMiniVariada"
{#AddAvatar}

[Icons]
Name: "{userprograms}\ZeraiME"; Filename: "{app}\versions\{#AppVersion}\python\pythonw.exe"; Parameters: """{app}\versions\{#AppVersion}\app\launcher.pyw"""; WorkingDir: "{app}\versions\{#AppVersion}\app"; IconFilename: "{app}\versions\{#AppVersion}\app\zeraime.ico"
Name: "{userdesktop}\ZeraiME"; Filename: "{app}\versions\{#AppVersion}\python\pythonw.exe"; Parameters: """{app}\versions\{#AppVersion}\app\launcher.pyw"""; WorkingDir: "{app}\versions\{#AppVersion}\app"; IconFilename: "{app}\versions\{#AppVersion}\app\zeraime.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\versions\{#AppVersion}\python\pythonw.exe"; Parameters: """{app}\versions\{#AppVersion}\app\launcher.pyw"""; WorkingDir: "{app}\versions\{#AppVersion}\app"; Description: "Abrir ZeraiME"; Flags: postinstall nowait skipifsilent

[Code]
var
  ExistingAvatars: String;

procedure RecordIfPresent(Name: String);
begin
  if DirExists(ExpandConstant('{userappdata}\ZeraiME\Avatares\') + Name) then
    ExistingAvatars := ExistingAvatars + Name + '|';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  ExistingAvatars := '|';
  RecordIfPresent('Zerai_Mini');
  RecordIfPresent('ZeraiMiniBlanco');
  RecordIfPresent('ZeraiMiniLavanda');
  RecordIfPresent('ZeraiMiniNaranja');
  RecordIfPresent('ZeraiMiniVariada');
end;

function ShouldInstallAvatar(Name: String): Boolean;
begin
  Result := Pos('|' + Name + '|', ExistingAvatars) = 0;
end;

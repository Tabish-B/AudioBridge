#define AppName "AudioBridge"
#define ProjectName "Preservation and Promotion of Endangered dialect of Erstwhile Doda District"
#define AppVersion GetEnv("AUDIOBRIDGE_VERSION")
#define RepoDir GetEnv("AUDIOBRIDGE_REPO_DIR")
#define BuildDir GetEnv("AUDIOBRIDGE_DIST_DIR")
#define InstallerDir GetEnv("AUDIOBRIDGE_INSTALLER_DIR")

#if AppVersion == ""
  #error "AUDIOBRIDGE_VERSION must be set by build-installer.ps1"
#endif
#if RepoDir == ""
  #error "AUDIOBRIDGE_REPO_DIR must be set by build-installer.ps1"
#endif
#if BuildDir == ""
  #error "AUDIOBRIDGE_DIST_DIR must be set by build-installer.ps1"
#endif
#if InstallerDir == ""
  #error "AUDIOBRIDGE_INSTALLER_DIR must be set by build-installer.ps1"
#endif

[Setup]
AppId={{A55A6425-48B5-4F79-8D40-BA5C535E0AF1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Tabish Butt
AppComments=AudioBridge is a desktop audio workspace for the {#ProjectName} project.
AppCopyright=Copyright (c) 2026 {#ProjectName}
VersionInfoDescription=AudioBridge Setup for {#ProjectName}
DefaultDirName={localappdata}\Programs\AudioBridge
DefaultGroupName=AudioBridge
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#RepoDir}\LICENSE
SetupIconFile={#RepoDir}\assets\icons\AudioBridge.ico
OutputDir={#InstallerDir}
OutputBaseFilename=AudioBridge-Setup-{#AppVersion}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
UninstallDisplayName={#AppName}
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\AudioBridge"; Filename: "{app}\AudioBridge.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\AudioBridge"; Filename: "{app}\AudioBridge.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\AudioBridge.exe"; Description: "Launch AudioBridge"; Flags: postinstall nowait skipifsilent

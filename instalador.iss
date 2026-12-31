#define AppName "FORNAX Forge"
#define AppDescription "Geração de material personalizado em lote"
#define AppVersion "1.4.4-alpha.2.1"
; Sem o "-alpha.1": os dados do arquivo só aceitam números.
#define NumericVersion Copy(AppVersion, 1, Pos("-", AppVersion + "-") - 1)
#define AppExeName "FORNAX_Forge.exe"
#define AppPublisher "Leonardo Joordan Belisário Lima da Silva"

[Setup]
; Não altere o AppId em versões futuras: ele identifica atualizações e desinstalações.
AppId={{F0599521-F254-4070-91F0-A13FF6F788DA}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppComments={#AppDescription}
AppPublisherURL=https://github.com/LeonardoJoordan/fornax-forge
AppSupportURL=https://github.com/LeonardoJoordan/fornax-forge/issues
AppUpdatesURL=https://github.com/LeonardoJoordan/fornax-forge/releases
VersionInfoVersion={#NumericVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppDescription}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#NumericVersion}
LicenseFile=build\main.dist\LICENSE
DefaultDirName={autopf}\FORNAX Forge
; Atualizar no diretório já instalado, sem desinstalar os dados do usuário.
UsePreviousAppDir=yes
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=build\installer-windows
OutputBaseFilename=Instalador-FORNAX-Forge-{#AppVersion}
SetupIconFile=assets\icons\fornax-forge.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
CloseApplicationsFilter={#AppExeName}
RestartApplications=no
; Pergunta o idioma, com o do computador já marcado (o das telas do Windows, e não
; o do formato de datas). Sem correspondência, vale o primeiro de [Languages].
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage

[Languages]
; O nome de cada idioma é o código usado pelo programa (core/i18n.py). O inglês
; fica em primeiro: é o que aparece marcado quando o computador usa outro idioma.
Name: "en_US"; MessagesFile: "compiler:Default.isl"; InfoAfterFile: "build\main.dist\docs\AVISO-DISTRIBUICAO-en.txt"
Name: "pt_BR"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"; InfoAfterFile: "build\main.dist\docs\AVISO-DISTRIBUICAO.txt"
Name: "es_ES"; MessagesFile: "compiler:Languages\Spanish.isl"; InfoAfterFile: "build\main.dist\docs\AVISO-DISTRIBUICAO-es.txt"

[CustomMessages]
en_US.DesktopShortcut=Create a desktop shortcut
pt_BR.DesktopShortcut=Criar um atalho na Área de Trabalho
es_ES.DesktopShortcut=Crear un acceso directo en el escritorio
en_US.ExtraIcons=Additional icons:
pt_BR.ExtraIcons=Ícones adicionais:
es_ES.ExtraIcons=Iconos adicionales:
en_US.LicensesIcon=Licenses and notices
pt_BR.LicensesIcon=Licenças e avisos
es_ES.LicensesIcon=Licencias y avisos
en_US.UninstallIcon=Uninstall {#AppName}
pt_BR.UninstallIcon=Desinstalar {#AppName}
es_ES.UninstallIcon=Desinstalar {#AppName}
en_US.FileType={#AppName} template
pt_BR.FileType=Modelo {#AppName}
es_ES.FileType=Plantilla de {#AppName}
en_US.RunNow=Run {#AppName}
pt_BR.RunNow=Executar {#AppName}
es_ES.RunNow=Ejecutar {#AppName}
en_US.UninstallQuestion=Do you want to uninstall {#AppName} and its installed components?
pt_BR.UninstallQuestion=Deseja desinstalar o {#AppName} e seus componentes instalados?
es_ES.UninstallQuestion=¿Desea desinstalar {#AppName} y sus componentes instalados?
en_US.UninstallEverything=Also remove preferences, logs, and local templates
pt_BR.UninstallEverything=Remover também preferências, logs e modelos locais
es_ES.UninstallEverything=Eliminar también las preferencias, los registros y las plantillas locales
en_US.UninstallButton=Uninstall
pt_BR.UninstallButton=Desinstalar
es_ES.UninstallButton=Desinstalar
en_US.CancelButton=Cancel
pt_BR.CancelButton=Cancelar
es_ES.CancelButton=Cancelar
en_US.StoppedToProtect=Setup was canceled to protect your work in progress.%nClose the program and try again.
pt_BR.StoppedToProtect=A instalação foi cancelada para proteger o trabalho em andamento.%nFeche o aplicativo e tente novamente.
es_ES.StoppedToProtect=La instalación se canceló para proteger el trabajo en curso.%nCierre el programa e inténtelo de nuevo.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; GroupDescription: "{cm:ExtraIcons}"; Flags: unchecked

[Files]
; Execute `python script_nuitka.py` antes de compilar este instalador.
Source: "build\main.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Plugin removido pelo build atual: uma atualização não deve conservar a cópia antiga.
; Alvo único e restrito; não apagar diretórios nem dados do usuário.
Type: files; Name: "{app}\PySide6\qt-plugins\imageformats\qpdf.dll"
; Atalhos desta mesma pasta com o nome em outro idioma, para não ficarem dobrados.
Type: files; Name: "{group}\Licenses and notices.lnk"
Type: files; Name: "{group}\Licenças e avisos.lnk"
Type: files; Name: "{group}\Licencias y avisos.lnk"
Type: files; Name: "{group}\Uninstall {#AppName}.lnk"
Type: files; Name: "{group}\Desinstalar {#AppName}.lnk"

[INI]
; O programa abre no idioma escolhido aqui, enquanto a pessoa não trocar em Configurações.
Filename: "{app}\instalacao.ini"; Section: "instalacao"; Key: "idioma"; String: "{language}"

[UninstallDelete]
Type: files; Name: "{app}\instalacao.ini"

[Icons]
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:LicensesIcon}"; Filename: "{app}\docs\THIRD_PARTY_LICENSES.md"
Name: "{group}\{cm:UninstallIcon}"; Filename: "{uninstallexe}"

[Registry]
Root: HKA; Subkey: "Software\Classes\.fornax"; ValueType: string; ValueName: ""; ValueData: "FornaxForge.Model"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.fornax"; ValueType: string; ValueName: "Content Type"; ValueData: "application/x-fornax-template"
Root: HKA; Subkey: "Software\Classes\FornaxForge.Model"; ValueType: string; ValueName: ""; ValueData: "{cm:FileType}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\FornaxForge.Model\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"
Root: HKA; Subkey: "Software\Classes\FornaxForge.Model\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent

[Code]
var
  FullCleanupRequested: Boolean;

function ConfirmFullUninstall(): Boolean;
var
  Form: TForm;
  PromptLabel: TLabel;
  CleanupCheckBox: TCheckBox;
  OkButton, CancelButton: TNewButton;
begin
  Form := TForm.Create(nil);
  try
    Form.ClientWidth := ScaleX(460);
    Form.ClientHeight := ScaleY(175);
    Form.Caption := CustomMessage('UninstallIcon');
    Form.Position := poScreenCenter;
    PromptLabel := TLabel.Create(Form);
    PromptLabel.Parent := Form;
    PromptLabel.Left := ScaleX(20);
    PromptLabel.Top := ScaleY(20);
    PromptLabel.Width := Form.ClientWidth - ScaleX(40);
    PromptLabel.Height := ScaleY(45);
    PromptLabel.AutoSize := False;
    PromptLabel.WordWrap := True;
    PromptLabel.Caption := CustomMessage('UninstallQuestion');
    PromptLabel.Font.Style := [fsBold];
    CleanupCheckBox := TCheckBox.Create(Form);
    CleanupCheckBox.Parent := Form;
    CleanupCheckBox.Left := ScaleX(20);
    CleanupCheckBox.Top := PromptLabel.Top + PromptLabel.Height + ScaleY(5);
    CleanupCheckBox.Width := Form.ClientWidth - ScaleX(40);
    CleanupCheckBox.Caption := CustomMessage('UninstallEverything');
    CleanupCheckBox.Checked := False;
    OkButton := TNewButton.Create(Form);
    OkButton.Parent := Form;
    OkButton.Width := ScaleX(90);
    OkButton.Caption := CustomMessage('UninstallButton');
    OkButton.ModalResult := mrYes;
    OkButton.Top := Form.ClientHeight - OkButton.Height - ScaleY(15);
    OkButton.Left := Form.ClientWidth - (OkButton.Width * 2) - ScaleX(25);
    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Width := ScaleX(90);
    CancelButton.Caption := CustomMessage('CancelButton');
    CancelButton.ModalResult := mrNo;
    CancelButton.Top := OkButton.Top;
    CancelButton.Left := Form.ClientWidth - CancelButton.Width - ScaleX(15);
    CancelButton.Cancel := True;
    CancelButton.Default := True;
    if Form.ShowModal() = mrYes then
    begin
      FullCleanupRequested := CleanupCheckBox.Checked;
      Result := True;
    end
    else
      Result := False;
  finally
    Form.Free;
  end;
end;

function InitializeUninstall(): Boolean;
begin
  FullCleanupRequested := False;
  if UninstallSilent then Result := True else Result := ConfirmFullUninstall();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and FullCleanupRequested then
  begin
    DelTree(ExpandConstant('{userappdata}\FornaxForge'), True, True, True);
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\FORNAX Forge\MainApp');
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpPreparing) and WizardForm.PreparingNoRadio.Checked then
  begin
    MsgBox(CustomMessage('StoppedToProtect'), mbInformation, MB_OK);
    Result := False;
    WizardForm.Close;
  end;
end;

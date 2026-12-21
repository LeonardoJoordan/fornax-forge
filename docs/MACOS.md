# FORNAX Forge no macOS

O mesmo código roda no Linux, no Windows e no macOS. Este documento reúne o
que é próprio do macOS. Validado em 2026-12-08 num Mac com Apple Silicon,
macOS 14 (Darwin 23.6), Python 3.13.5 e Qt 6.11.3.

## Executar pelo código

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

## Apresentação nativa

- **Ícone do Dock.** No macOS (11 em diante), os ícones seguem a grade da
  Apple: numa tela de 1024 px, o desenho ocupa o quadrado central de 824 px,
  com cantos contínuos (superelipse) e uma sombra suave. O ícone das outras
  plataformas ocupa a tela inteira e ficava bem maior que os vizinhos no Dock.
  `tools/generate_macos_icon.py` gera, a partir de
  `assets/icons/fornax-forge.svg`, o `assets/icons/fornax-forge-macos_1024.png`
  (Dock ao rodar pelo código, escolhido por `application_icon_path` em
  `core/resources.py`) e o `assets/icons/fornax-forge.icns` (pacote `.app`,
  com todos os tamanhos, inclusive Retina). Ao mudar o SVG, rode o script de
  novo.
- **Nome na barra de menus.** Rodando pelo código, o macOS mostraria "python"
  no menu do aplicativo. `set_process_name` (`core/macos.py`), chamado por
  `configure_qt_environment` antes de o Qt existir, coloca "FORNAX Forge" no
  `CFBundleName` do processo. O pacote `.app` já traz o nome no `Info.plist`.
- **Menu do aplicativo.** "Sair" e "Sobre o FORNAX Forge" vão para o menu
  "FORNAX Forge" (⌘Q encerra). Os demais itens têm o papel fixado em
  `NoRole`: sem isso, a heurística do Qt levaria "Configurar saída…" (começa
  com "Config") para o menu do aplicativo como "Preferências".
- **Atalhos escritos.** O Qt já associa Ctrl a ⌘ nos atalhos, no
  Ctrl + clique e no Ctrl + roda. Os textos escritos à mão ("Negrito (Ctrl+B)",
  tutoriais, ajuda) aparecem com ⌘, ⇧ e ⌥ (`native_shortcut_text`, aplicada em
  `tr()` e na leitura da ajuda). As chaves de tradução não mudam.
- **Título das janelas de mensagem.** O Qt descarta o título de toda
  `QMessageBox` no macOS, porque as regras da Apple não preveem título em
  alertas, e o cabeçalho que o programa desenha dentro da janela saía vazio.
  `_keep_message_titles` (`core/dialog_buttons.py`) guarda o título antes
  disso, em `setWindowTitle` e em `QMessageBox.question`, `information`,
  `warning` e `critical`. O título passado direto ao construtor continua
  perdido no Mac: use `setWindowTitle`.
- **Largura de rótulos.** A fonte padrão do macOS é menor que a do tema (no
  Linux e no Windows, não). Fixar a largura pelo `sizeHint` antes de o estilo
  ser aplicado corta o texto, como acontecia com "Salvar em" e "Formato". No
  Mac, a coluna da grade dá a largura desses rótulos.

## Memória disponível

`available_memory_bytes` (`core/performance.py`) consulta o sistema pela API
Mach (`host_statistics64`): memória livre mais a inativa, o mesmo critério do
psutil. Antes, no macOS, valia só o orçamento nominal do perfil de exportação.

## Fontes

O banco de fontes do macOS (CoreText) registra a Inter ExtraBold com peso 900;
pedir o peso 800 traz a Black. Isso também acontece com o motor FreeType
(`cocoa:fontengine=freetype`), porque o peso vem do registro e não do desenho.
Modelos e editor usam só 400 e 700, então **o material gerado é igual nas três
plataformas**. Só o negrito da planilha (800) aparece um pouco mais grosso no
Mac. O teste de pesos da interface pula esse caso no macOS, com o motivo.

## Testes

`tests/run_tests.py` isola cada arquivo de teste:

- `FORNAX_SETTINGS_DIR` leva as preferências para `.ini` numa pasta
  temporária. No macOS as preferências nativas ficam em
  `~/Library/Preferences/com.fornax-forge.MainApp.plist`, e no Windows no
  registro; ambas ignoram HOME/XDG/APPDATA. Antes desta variável, a suíte
  gravava nas preferências reais do usuário no Mac e no Windows.
- `TMPDIR`/`TEMP`/`TMP` apontam para uma pasta dentro da área isolada, pelo
  caminho real. No macOS, `/var` é um atalho para `/private/var`, e os caminhos
  resolvidos pelo programa não batiam com os montados pelos testes.

Os testes que dependem do `pdftoppm` (Poppler) são pulados sem ele
(`brew install poppler` para rodá-los). O seletor de fontes do editor usa a
DejaVu Serif no Linux e a Georgia ou a Times no macOS e no Windows.

## Pacote `.app` e `.dmg`

`script_nuitka.py` monta o `.app` e o `.dmg` num ambiente limpo:

```bash
python3.13 -m venv .venv-macos-build
.venv-macos-build/bin/python -m pip install -r requirements-build.txt
.venv-macos-build/bin/python script_nuitka.py
```

O Python precisa ter a biblioteca compartilhada (`libpython3.13.dylib`), como
o do pyenv e o do python.org.

No macOS o Nuitka só copia bibliotecas que estão dentro da instalação do
Python. O Python do pyenv e o do Homebrew usam o OpenSSL e o xz do Homebrew,
que ficam fora dela, e o build parava com "problem with dependency scan of
_hashlib". Por isso:

- `scripts/nuitka-macos.config.yml` manda levar essas bibliotecas junto com
  `_hashlib` e `_lzma` (`package-system-dlls`);
- `ssl` fica fora do pacote do Mac (`--nofollow-import-to=ssl,_ssl`). O
  programa não acessa a rede, e o `ssl` só chegava por módulos da biblioteca
  padrão que o tratam como opcional. O Nuitka não aceita configuração própria
  para o `_ssl`, que ele já configura. A assinatura é **ad hoc**: não é Developer ID
nem notarização. Num Mac que não montou o pacote, o Gatekeeper pede para abrir
com o botão direito → Abrir, ou pelo Ajustes do Sistema → Privacidade e
Segurança.

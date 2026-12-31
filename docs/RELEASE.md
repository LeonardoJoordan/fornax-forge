# Preparação verificável de releases

Não publicar um pacote apenas porque compilou. A validação instalada, fontes
correspondentes e obrigações dos componentes nativos exigem confirmação por
artefato. O processo abaixo não acrescenta rede ao aplicativo.

## Ambiente e seleção

1. Criar venv limpo com Python 3.13; instalar `requirements-build.txt`.
   Para regenerar locks, usar pip-tools em ambiente separado.
2. Gerar locks com hashes no SO/arquitetura alvo usando pip-compile:
   `pip-compile --generate-hashes --output-file build/runtime.lock requirements.txt`
   e repetir para `requirements-build.txt`. Arquivar os locks e os wheels/sdists.
   O lock `requirements/linux-py313-runtime.lock` foi validado apenas em Linux
   x86_64/Python 3.13; não presume validação em Windows/macOS ou outras arquiteturas.
3. Instalar em outro venv com `pip install --require-hashes -r <lock>`.
4. Executar os testes do repositório e validar os fluxos do aplicativo e a
   instalação no SO alvo. A seleção de recursos do pacote exclui a suíte de testes
   e as evidências locais de desenvolvimento.
5. `python script_nuitka.py` prepara uma árvore permitida em `build/`, compila e
   gera relatório Nuitka, relatório de licenças e inventário dos arquivos reais.
   Testes, caches, planos e README.pdf não entram nessa árvore.

Os wrappers `PySide6_Essentials` e `shiboken6` ficam separados e substituíveis.
Não instalar o metapacote PySide6/Addons no ambiente de release. Não remover
DLLs/SOs por tentativa: conferir dependências nativas e executar a validação.
O handler `qpdf` é removido da saída standalone porque Essentials o inclui
sem sua dependência QtPdf; o FORNAX não usa esse handler e continua gerando PDFs
com pypdf. O inventário final registra a saída após essa remoção.
No Linux, o pacote inclui os plugins de método de entrada (`platforminputcontexts`:
compose e IBus). Sem eles, as teclas mortas não formam acentos no AppImage. O
plugin do teclado virtual sai depois da compilação pelo mesmo motivo do `qpdf`:
a biblioteca dele (QtVirtualKeyboard) não está nos Essentials.
A redução do conjunto Qt não equivale a uma auditoria completa de suas licenças.

## Renderização de fontes no Windows

As entradas `main.py`, `features/workspace/main.py` e `features/editor/main.py`
configuram o Qt por `core/qt_bootstrap.py`, antes de importar PySide6. No Windows,
o padrão é `QT_QPA_PLATFORM=windows:fontengine=freetype`. Uma variável já definida
pelo usuário ou pelo ambiente é preservada, incluindo `offscreen` nos testes.
Linux e macOS mantêm suas configurações de plataforma (no macOS, o FreeType
não corrige o peso das fontes; ver [MACOS.md](MACOS.md)).

O FreeType vale para todo o processo, incluindo editor, prévia e geração.
Validar texto, quebras de linha, PNG/PDF e escalas 100%, 125% e 150% no Windows.
A configuração acompanha o executável Nuitka após recompilá-lo; conferir o
standalone e o instalador finais. Para comparação com o motor padrão do Windows,
iniciar um processo com `QT_QPA_PLATFORM=windows` explicitamente definido.

## Ícone e apresentação do aplicativo

Os arquivos em `assets/icons/fornax-forge*` são a revisão fornecida pelo autor
em 11/10/2026, exceto o ICNS e o `fornax-forge-macos_1024.png`, gerados do SVG
por `tools/generate_macos_icon.py` na grade de ícones da Apple (ver
[MACOS.md](MACOS.md)). Usar o ICO no executável/instalador Windows, o ICNS no
bundle macOS, o `fornax-forge-macos_1024.png` no Dock ao rodar pelo código e os
PNGs na interface e no AppImage. O SVG também é instalado no tema
hicolor escalável pelo Flatpak e pela integração Linux por usuário. SVG e ICNS
fazem parte da seleção explícita dos recursos de release.

Os títulos principais usam `contexto — FORNAX Forge`, mantendo o nome de
apresentação Qt igual nos dois pontos de entrada. Os identificadores de dados
e de instalação permanecem independentes desses títulos.

No macOS, o script preserva `CFBundleIdentifier` e `CFBundleExecutable`, ajusta
os nomes visíveis e a associação `.fornax`, renova a assinatura **ad hoc** após
alterar o `Info.plist` e verifica o bundle antes de inventariar e criar o DMG.
Essa assinatura local não é assinatura Developer ID nem notarização da Apple.
Validar o ícone no Finder/Dock e a instalação no macOS alvo; testes simulados
em Linux não substituem essa validação.

## Versão e atualização

A versão do produto é `1.4.4-alpha.2.1`, definida em `core/version.py`. Manter o
`AppVersion` de `instalador.iss` sincronizado; a tela Sobre, os pontos de entrada
Qt e os metadados Nuitka usam a constante Python. Essa versão não é a versão do
formato dos documentos: não alterar o schema apenas por lançar uma release.

Versões de teste levam o número da versão que vão virar: `-alpha.N` ainda recebe
ajustes, `-beta.N` está completa mas pode ter defeitos, `-rc.N` é candidata a
final. Uma correção pequena num teste já publicado acrescenta um número: `-alpha.2.1`. No GitHub, saem marcadas como pré-release. O executável leva só os números
(`NUMERIC_VERSION`), porque o Windows e o macOS não aceitam o final com letras.

Preservar o AppId do instalador, o ID `com.leobelisario.FornaxForge`, o nome
do executável e o namespace de preferências `FORNAX Forge` / `MainApp`.
No Windows, executar o novo instalador sobre a instalação existente, no mesmo
diretório; não é necessário desinstalar primeiro. A atualização substitui os
arquivos distribuídos, mantendo a biblioteca em `%APPDATA%\FornaxForge` e as
preferências. A desinstalação só apaga esses dados se o usuário marcar
explicitamente a opção de limpeza completa.

No Flatpak, atualizar mantendo ID, arquitetura, branch e escopo de instalação
(usuário ou sistema). No AppImage, substituir o arquivo antigo pelo novo;
o AppImage não desinstala automaticamente a cópia anterior. Trocar entre
AppImage e Flatpak não é uma atualização no mesmo armazenamento: a sandbox
do Flatpak mantém seus próprios dados. Exportar/importar os modelos quando
for necessário mudar de formato.

Antes de publicar, testar a atualização de uma instalação anterior no SO alvo,
com biblioteca descartável: guardar modelos, tema, idioma e visibilidade do log;
atualizar; confirmar versão, arquivos, preferências, associação `.fornax` e
ausência de um segundo cadastro do mesmo produto. Testes de código em Linux
não substituem essa validação do instalador Windows.

## Evidências e fontes

- `scripts/release_tools.py notices --output build/package-notices` copia avisos
  encontrados nos pacotes exatos e registra ausências. A pasta não é uma
  declaração de completude: componentes Rust, OpenSSL e dependências do Qt
  incorporadas estaticamente precisam de seus próprios avisos.
- `scripts/release_tools.py inventory --artifact <pasta> --output <pasta-externa>`
  produz SHA256SUMS, inventário, commit/árvore suja e SBOM CycloneDX de arquivos.
  Com `--nuitka-report build/compilation-report.xml`, também gera
  `components.cdx.json` com as distribuições Python efetivamente identificadas
  pelo compilador e suas versões. O inventário do ambiente está separado: instalado no venv não significa
  distribuído no binário. O SBOM de arquivos não substitui um SBOM de componentes
  nativos revisado. Não publicar relatórios com caminhos privados sem revisão.
- `python scripts/fetch_qt_sources.py build/corresponding-sources` baixa os
  fontes oficiais de QtBase, QtSvg, QtWayland, QtImageFormats e PySide/Shiboken
  6.11.3, verifica cada SHA-256 oficial e grava `qt-sources.json`. Esses arquivos
  precisam acompanhar a publicação pelo meio escolhido; estarem no computador
  do desenvolvedor não significa que foram entregues aos destinatários.
- `scripts/extract_qt_notices.py` preserva os avisos dos fontes Qt verificados;
  `scripts/fetch_rust_notices.py` faz a coleta das crates externas e seus avisos
  a partir do SBOM upstream de cryptography, verificando checksums do crates.io.
  Esses scripts são exclusivos da preparação de release.
- Arquivar as fontes correspondentes exatas de Python, Qt, PySide/Shiboken e
  demais componentes que as exigem, com hashes, alterações e instruções de build.
  Não considerar um link genérico upstream suficiente. Para o código próprio,
  usar o commit exato e também todas as mudanças locais; não lançar árvore suja.
- Preservar GPL/LGPL, licenças de ícones e fonte, exceção do runtime Nuitka e
  avisos de cada dependência efetivamente incluída. `docs/licenses` acompanha
  os três formatos de distribuição. Conferir o artefato final instalado.
- Testar a substituição/recombinação das bibliotecas Qt compatíveis em uma cópia
  do pacote e registrar o resultado por plataforma. Não prometer suporte à
  biblioteca modificada; não impedir os direitos previstos na licença.

## Flatpak

O manifesto antigo usava GNOME 47 e downloads pip durante o build. O manifesto
atual requer runtime/SDK 50 e um wheelhouse preparado para o Python/arquitetura
exatos do SDK, em `build/flatpak-wheels`, mais seu `requirements.lock` com hashes.
O build instala sem rede (`--no-index --require-hashes`); não reutilizar wheels
nativos do Python do host sem conferir a ABI. Preparar wheels com `pip download
--require-hashes -r <lock> --dest build/flatpak-wheels` e copiar o lock para
`build/flatpak-wheels/requirements.lock`. Testar o pacote dentro da sandbox.

Para preparar as dependências na raiz do projeto, com o SDK 50 usando Python
3.13 e arquitetura x86_64:

```bash
flatpak install flathub org.gnome.Platform//50 org.gnome.Sdk//50
flatpak run --command=python3 org.gnome.Sdk//50 --version
mkdir -p build/flatpak-wheels
flatpak run --share=network --filesystem="$PWD" --command=python3 org.gnome.Sdk//50 \
  -m pip --isolated download --index-url=https://pypi.org/simple --no-cache-dir \
  --only-binary=:all: --require-hashes \
  -r "$PWD/requirements/linux-py313-runtime.lock" \
  --dest "$PWD/build/flatpak-wheels"
cp requirements/linux-py313-runtime.lock build/flatpak-wheels/requirements.lock
```

Se o SDK usar outra versão de Python ou arquitetura, preparar um lock
correspondente antes de baixar. As dependências instaladas na `.venv` do host
não substituem essa pasta. Refazer a preparação quando as versões mudarem.

Verificar novamente suporte da base antes de publicar:
https://release.gnome.org/calendar/

## Checksums, assinatura e publicação

Gerar SHA-256 dos instaladores finais, após todas as modificações. SHA256SUMS
sozinho detecta corrupção; não autentica o distribuidor. Os scripts registram
`signed: false`; não há chave configurada ou assinatura de release implantada.
Antes de publicar, definir quem controla a chave e fornecer instruções de
verificação, ou informar expressamente que o release não está assinado.

Antes de enviar código, executar uma varredura de segredos. Resultados não devem
expor os segredos encontrados. Se houver credencial real, revogar/rotacionar antes
de limpar o histórico. Não reescrever o histórico automaticamente.

## Número da versão e notas da release

Decisão do autor (2026-12-09). Na versão `X.Y.Z`:

- **X** é o projeto. Mudar o X é uma reformulação, quase um programa novo.
- **Y** traz ferramentas ou funcionalidades novas, que acrescentam opções.
- **Z** traz pequenas correções e ajustes: o programa mantém a mesma cara e as
  mesmas funcionalidades.

As notas de cada release seguem esta ordem, em vez de falar só da última
versão:

1. O que esta versão `X.Y.Z` muda ou corrige.
2. Resumo curto das correções das versões `X.Y.1` até `X.Y.(Z-1)`.
3. Principais novidades da `X.Y` e um resumo das versões `X.(Y-1)` até `X.0`.
4. Explicação geral da versão `X`: o que é o programa e seus recursos.

Depois vêm downloads, instalação, verificações, fontes, hashes e licença.
Quando um sistema ficar numa versão anterior, dizer qual e por quê.

## AppImage Linux — preparação local

O AppImage usa o standalone Nuitka; não usa o SDK ou wheelhouse do Flatpak.

### Pacote para publicar: dentro do Ubuntu 22.04

Um programa compilado num Linux só abre nele e nos mais novos: a biblioteca
básica do sistema (glibc) não tem as funções novas nos antigos. Até a
1.4.4-alpha.1, o AppImage era compilado no Linux Mint 22 e não abria no Mint 21.
O pacote publicado sai de um Ubuntu 22.04 (glibc 2.35), num contêiner Docker, e
abre do **Linux Mint 21 e do Ubuntu 22.04 em diante**:

```bash
bash script_appimage_ubuntu.sh
```

O script monta a imagem (`scripts/ubuntu-2204.Dockerfile`, com o Python 3.13.11
oficial conferido por hash), compila o **último commit** sem rede e recusa o
pacote se ele exigir uma glibc mais nova que a 2.35. O AppImage sai na raiz, e o
inventário, em `build/ubuntu-2204/src/build/release-inventory`. Precisa do
`appimagetool` e do runtime, como descrito abaixo.

Não baixar para o Ubuntu 20.04: os pacotes do Qt 6.11 e do `cryptography` exigem
glibc 2.34. No Mint 20.3, o caminho é o Flatpak, que leva a própria base. Do Mint
20.0 ao 20.2, o Flatpak (1.6.5) não lê mais o catálogo do Flathub e não instala.

A `libxcb-cursor` vai dentro do pacote (`include_xcb_cursor`): sem ela o Qt não
abre janela, e um Ubuntu recém-instalado não a tem. `collect_native_notices`
registra a versão e a licença de cada biblioteca do sistema incluída, e
`check_native_libraries` recusa o pacote se alguma ficar fora do registro. Depois
de atualizar a imagem, copiar esses avisos para `docs/licenses/linux-native`.

### No próprio computador, para testes

Criar um ambiente separado evita incluir PySide6/Addons do ambiente de edição:

```bash
python3 -m venv .venv-appimage
.venv-appimage/bin/python -m pip install --require-hashes -r requirements/linux-py313-build.lock
.venv-appimage/bin/python -m pip check
.venv-appimage/bin/python script_nuitka.py
```

Esse lock foi validado em Linux x86_64/Python 3.13. Em outra combinação, gerar
um lock correspondente. Compilação exige compilador e ferramentas do Nuitka.

Colocar `appimagetool` executável na raiz, obtido do repositório oficial
`AppImage/appimagetool`, verificando o hash. Para usar um runtime previamente
baixado e verificado de `AppImage/type2-runtime`:

```bash
FORNAX_APPIMAGE_RUNTIME="$PWD/build/appimage-tools/runtime-x86_64" bash script_appimage.sh
./FORNAX_Forge.AppImage
sha256sum FORNAX_Forge.AppImage
```

O script reconstrói `FORNAX_Forge.AppDir` e gera `FORNAX_Forge.AppImage` na raiz.
Sem `FORNAX_APPIMAGE_RUNTIME`, o appimagetool pode baixar seu runtime ao empacotar.
Preservar versões, URLs e hashes: o rótulo upstream `continuous` é mutável.
A preparação usa rede; isso não adiciona atualização automática ao aplicativo.

Antes de distribuir, testar o AppImage em outro computador/distribuição alvo,
sem Python/venv do projeto. Bibliotecas do host podem impor requisitos mínimos;
gerar AppImage não garante compatibilidade com toda distribuição antiga.
Validar interface, geração, importação/exportação e associação separadamente.

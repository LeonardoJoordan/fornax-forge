# Travamentos e fechamentos sem aviso — investigação de 2026-12-18

## Relato

No Windows de um amigo do usuário, o FORNAX fechou sozinho várias vezes, uma
delas logo depois de minimizar. Versão desconhecida; não se sabe se apareceu a
janela "Erro fatal".

Erros de Python abrem "Erro fatal" e gravam `crash_log.txt` (em
`%APPDATA%\FornaxForge\logs` ou, se falhar, `%LOCALAPPDATA%\FornaxForge\diagnostics`).
Sumir sem aviso aponta para falha nativa ou para uma janela travada que a
pessoa ou o Windows fechou.

## Como foi investigado (Windows 11, 32 threads)

- Log de eventos (`Get-WinEvent`, Aplicativo, IDs 1000/1001/1002) e
  `C:\ProgramData\Microsoft\Windows\WER\ReportArchive`.
- Programa aberto numa pasta isolada e dirigido pelo controle local:
  trocas rápidas de modelo, tabela com 120 linhas, geração PNG e PDF, capturas
  de tela durante a geração, editor aberto, e a janela minimizada e restaurada
  o tempo todo (`ShowWindow`). O roteiro ficou em
  [tools/diagnostico_travamentos.py](../tools/diagnostico_travamentos.py).
- No código-fonte, `faulthandler` com vigia: um `QTimer` da interface rearma
  `faulthandler.dump_traceback_later` a cada segundo. Essa função roda numa
  thread em C, sem o GIL, e grava as pilhas de todas as threads quando a
  interface fica parada. Um pulso de 100 ms mede cada parada da interface.

## O que se comprovou

### 1. Travamento definitivo (todas as versões publicadas até a 1.4.0)

O FORNAX 1.4.0 instalado travou no começo de uma geração em PDF: 0% de CPU,
`IsHungAppWindow` verdadeiro ("Não está respondendo"), sem volta. Com o código
da 1.4.0 (`main` em `1f4adec`) e o vigia, a interface estava parada em
`renderer.py` `_get_image`, num `QImageReader` sobre um `QBuffer` criado pelo
Python. Chegou lá ao atualizar a prévia depois de uma mudança na tabela,
enquanto 30 threads de geração desenhavam. É o defeito descrito em
`core/image_bytes.py`: o Qt lê o buffer segurando uma trava interna e cada
leitura volta ao Python, que precisa do GIL; outra thread segura o GIL e espera
a mesma trava. O padrão existe desde a primeira versão (v1.3.2 e v1.3.4
também o têm).

Para quem usa: a janela congela, fica branca ao restaurar, e some quando a
pessoa fecha ou aceita "Fechar o programa". Não há "Erro fatal" nem
`crash_log.txt`; o Windows registra o evento 1002 (travamento) quando a pessoa
fecha a janela travada.

A branch `documento/fundo-e-predefinicao` já trocava a leitura das imagens do
desenho e do editor por `decode_image_bytes`. Restavam dois pontos, corrigidos
depois desta investigação a pedido do usuário:

- `_validate_image_asset` (`core/fornax_container.py`), que examina cada imagem
  ao abrir um modelo: agora lê largura e altura do cabeçalho
  (`raster_size`, `svg_size` em `core/image_bytes.py`), sem decodificar.
- A captura de tela do controle por IA sem `saida`
  (`features/workspace/live_control.py`): o PNG é montado em memória com
  `zlib` (`encode_png`). Gravar num temporário não serve: a captura pode
  mostrar a planilha, que nunca vai para o disco.

**Regra:** não usar `QImageReader`, `QImageWriter` nem `QImage.save/load` com
`QBuffer` ou outro `QIODevice` criado pelo Python. Com arquivo pelo caminho
(`QImageReader(str(caminho))`) não há problema: o `QFile` é do Qt.

### 2. Fechamento sem aviso por erro em cascata (1.4.0)

O código da 1.4.0 fechou sozinho em 2 de 2 tentativas, sem nenhuma janela,
logo depois de gerar um organograma e abrir o editor com a janela sendo
minimizada e restaurada. O `faulthandler` registrou `Windows fatal exception:
stack overflow`, com 50 chamadas seguidas de `global_exception_handler`, e o
`crash_log.txt` ganhou 170 registros em 7 segundos. O mecanismo:

1. O coletor de lixo do Python desfaz um ciclo entre um controle e a sua
   contraluz (`Backlight`, de `core/backlight.py`, nova na 1.4.0): limpa os
   atributos da contraluz antes de o Qt destruir o controle.
2. Ao ser destruído, o controle ainda manda eventos e pinturas à contraluz,
   que dá `AttributeError: 'Backlight' object has no attribute 'host'`.
3. O erro chega a `global_exception_handler`, que abre "Erro fatal" com
   `exec()`. Esse laço de eventos entrega mais eventos à contraluz, que dá
   novo erro, que abre outro aviso dentro do primeiro, até estourar a pilha.

O coletor roda em qualquer momento, por isso o fechamento parece aleatório e
pode vir logo depois de minimizar (os eventos de ocultar passam pelos mesmos
filtros). O 1.4.0 instalado não caiu na única tentativa por esse caminho,
porque depende de quando o coletor roda, mas o código é o mesmo. Correções:

- A contraluz (`Backlight`, `_HostedLights`, `BacklightDelegate`,
  `BacklightMenu`) tem valores de classe e a guarda `_ready`: chamada depois
  de desfeita, não faz nada.
- `global_exception_handler` (`features/workspace/main.py`) não abre um
  segundo aviso enquanto o primeiro está aberto (o relatório é salvo). Um erro
  em outra thread é salvo e o aviso vai para a thread da interface
  (`_FatalErrorRelay`): janela criada fora dela derruba o Qt.

Com as correções, o mesmo roteiro não caiu (2 de 2) e nem criou
`crash_log.txt`.

### 3. Janela parada por segundos durante a geração de PDF

Mesmo sem o travamento, a geração de 120 PDFs deixava a interface até 26 s
parada quando a janela era minimizada e restaurada, e até 5,7 s sem mexer nela.
O Windows mostra "Não está respondendo" depois de 5 s, e fechar nessa hora
encerra o programa. Causa: as threads de geração rodando Python ao mesmo
tempo (sobretudo o pypdf, que corrige o tamanho exato do papel em cada PDF)
deixam a thread da interface esperando a vez do GIL a cada chamada.

Medido (2 modelos, 120 PDFs cada; PC de 32 threads):

| Variante | Tempo dos PDFs | Paradas > 1 s | Maior parada |
|---|---|---|---|
| Antes (30 threads) | 20,5 s e 25,9 s | 14 | 5,7 s |
| pypdf em no máximo 2 threads | 20,6 s e 26,1 s | 1 | 1,6 s |
| 8 threads no total | 21,2 s e 25,4 s | 0 | — |

Em PNG, ao contrário, o número de threads importa (120 PNGs: 4,7 s com 30
threads, 8,0 s com 8, 13,7 s com 4), porque a compressão roda no Qt, fora do
GIL. Por isso **o total de threads não foi limitado**. As correções:

- `PYPDF_CONCURRENCY = 2` em `features/generator/pdf_links.py`: no máximo
  duas threads reescrevem PDFs juntas. O pypdf já andava uma thread por vez
  por causa do GIL; a geração leva o mesmo tempo.
- `get_app_data_dir` (`core/paths.py`) migra uma vez por processo. Antes, cada
  linha do registro e cada modelo aberto relia o arquivo de migração.
- O painel de registro (`shared/log_panel.py`) mostra cada linha na hora e
  grava o `app.log` em lotes a cada 0,5 s, com a hora de cada linha (e ao
  fechar o programa). Antes, abria o arquivo a cada cartão gerado.

Sem mexer na janela, as paradas na geração de PDF caíram para no máximo
1,5 s. Minimizando e restaurando sem parar (a janela é toda repintada, com
muitas chamadas ao Python), ainda houve paradas de até 18 s com 30 threads e
de até 9,4 s com 3 threads, como num PC de 4 núcleos. A causa que resta:

- **`QPainter.drawImage` num `QPdfWriter` segura o GIL** enquanto o Qt
  comprime a imagem do cartão a 300 DPI: cerca de 100 ms por cartão A4 neste
  PC, mais num PC antigo. Nenhuma variante de `drawImage`/`drawPixmap` solta
  o GIL (medido com uma thread contando os próprios atrasos). Imagens
  repetidas são reaproveitadas pelo Qt e não custam de novo.
- Não é o pypdf (desligado no laboratório, as paradas continuaram) nem o
  intervalo de troca do GIL (`sys.setswitchinterval(0.001)` não mudou nada).
- No PNG não acontece: a gravação não segura o GIL por tanto tempo.

Proposta, aguardando decisão do usuário: montar as páginas dos PDFs
rasterizados sem o `QPainter`, comprimindo a imagem com `zlib` (que solta o GIL) e gravando a
página já com a medida exata em pontos. Isso dispensaria também a correção do
papel pelo pypdf. Mexe na saída, a parte mais sensível do programa: exige
comparar página a página com a saída atual (medida, cor, transparência,
links) antes de adotar.

### 4. Falhas nativas vistas só nos testes

Duas falhas em `pyside6.abi3.dll` (exceção `0xc0000005`, deslocamento
`0x1b27c`, dentro de `PySide::SignalManager::retrieveMetaObject`): o Qt pediu
o `metaObject()` de um objeto Python que já não existia. Apareceram em
`test_signature_preview`, que apagava a janela com `deleteLater` sem esperar as
threads de prévia; o programa espera essas threads no `closeEvent`. O teste
agora as espera.

`test_text_flow` derrubava o processo no Windows em toda rodada
(`VCRUNTIME140.dll`): lia os bytes de um `QImage` temporário, já liberado.
O mesmo padrão foi corrigido em `test_editor_copy_insertion` e
`test_starter_gallery_cache`. Escondido pela queda, um teste de margem de
`test_text_flow` conferia o fundo no centro da folha, onde no Windows cai uma
letra; passou a conferir na lateral.

### Descartados

- Minimizar sozinho: dezenas de ciclos, com e sem o editor aberto, sem falha.
  Não há código que divida pelo tamanho da janela minimizada.
- Memória livre: `GlobalMemoryStatusEx` confere com o Windows.

## Para quem relatar o problema

Perguntar: a versão (Ajuda → Sobre); se a janela ficou branca ou mostrou
"Não está respondendo" antes de sumir; se clicou no X ou em "Fechar o
programa"; o que fazia (gerando, acabou de clicar em Gerar, mexendo na
tabela); se o modelo tem imagens; versão do Windows e núcleos do processador.

Onde procurar no Windows:

- `%APPDATA%\FornaxForge\logs\crash_log.txt` e
  `%LOCALAPPDATA%\FornaxForge\diagnostics`. Dezenas de `AttributeError` no
  mesmo segundo, com `backlight.py` nas linhas, indicam o fechamento em
  cascata do item 2; arquivos vazios reforçam o travamento do item 1;
- Visualizador de Eventos → Logs do Windows → Aplicativo, IDs 1002
  (travamento) e 1000 (falha), ou no PowerShell:
  `Get-WinEvent -FilterHashtable @{LogName='Application'; Id=1000,1002} | Where-Object Message -match 'FORNAX|python' | Format-List TimeCreated, Id, Message`;
- `C:\ProgramData\Microsoft\Windows\WER\ReportArchive`: pastas
  `AppHang_FORNAX…` ou `AppCrash_FORNAX…`.

## Proposta aguardando decisão: registro de falhas nativas

Abrir no início do programa um `logs\native_crash.log` (data e versão no
cabeçalho) e chamar `faulthandler.enable(file=..., all_threads=True)`; para
travamentos, o mesmo vigia do roteiro com 30 s. Registra só nomes de arquivo,
linhas e funções, nunca valores da planilha. Falta conferir quanto das pilhas
aparece no build do Nuitka.

## Repetir em outros sistemas

O roteiro roda no Linux e no macOS (canal de controle e pasta isolados), mas
o minimizar/restaurar automático é só do Windows; nos outros, minimizar à mão
durante a geração ou acrescentar `xdotool`/`wmctrl` (X11) ao roteiro. Vale
repetir lá: o travamento do item 1 depende do Qt e do PySide, não do Windows,
e a disputa do GIL do item 2 depende do número de núcleos.

```bash
python tools/diagnostico_travamentos.py                  # código-fonte, com pilhas
python tools/diagnostico_travamentos.py --threads 3      # como um PC de 4 núcleos
python tools/diagnostico_travamentos.py --programa /caminho/do/FORNAX
```

O resultado sai no fim ("RESULTADO: …"), com o número de paradas da
interface; a pasta de trabalho só é mantida quando há problema ou com
`--manter`. Os arquivos gerados são apagados. `--excecoes` grava a mensagem
completa de cada exceção em `pilhas.log` (pode conter texto do modelo; o
`crash_log.txt` do programa guarda só o tipo e as linhas). No Windows, uma
janela travada faz `ShowWindow` esperar para sempre: o roteiro usa
`ShowWindowAsync` e mede a resposta com `SendMessageTimeout`.

Um FORNAX travado e encerrado à força pode ficar alguns minutos (ou até
reiniciar o computador) terminando no Windows, ainda com o canal de controle;
por isso cada execução do roteiro usa um nome de canal próprio.

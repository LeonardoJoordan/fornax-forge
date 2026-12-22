# Travamentos e fechamentos sem aviso

Duas investigações: a de 2026-12-18, abaixo, corrigida na 1.4.1, e a de
2026-12-22, [no fim](#segunda-investigação--2026-12-22), feita depois que o
problema voltou na 1.4.1. Para examinar um caso novo, comece por
[Para quem relatar o problema](#para-quem-relatar-o-problema).

# Investigação de 2026-12-18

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
tabela, **acabou de fechar o editor**); se clica duas vezes no X; se, ao abrir
de novo, **a tabela ainda estava preenchida** (nesse caso o programa não tinha
fechado: a tabela só existe na memória, e abrir o FORNAX outra vez só traz de
volta a janela que já estava aberta); se o modelo tem imagens; versão do
Windows e núcleos do processador.

Onde procurar no Windows:

- `%APPDATA%\FornaxForge\logs\sessoes.log` (depois da 1.4.1): diz como cada
  sessão terminou. "Janela principal fechada", com ou sem "logo depois do
  editor", e "encerrou normalmente": alguém fechou a janela. "Terminou sem
  registro de fechamento", na abertura seguinte: caiu, foi encerrado à força ou
  o computador desligou;
- `queda_nativa.log`, na mesma pasta: as pilhas de uma falha dentro do Qt ou do
  Windows. Pode ter registros de exceções que o Windows tratou sem o programa
  cair. É o `sessoes.log` que diz se ele caiu;
- `%APPDATA%\FornaxForge\logs\crash_log.txt` e
  `%LOCALAPPDATA%\FornaxForge\diagnostics`. Dezenas de `AttributeError` no
  mesmo segundo, com `backlight.py` nas linhas, indicam o fechamento em
  cascata do item 2; arquivos vazios reforçam o travamento do item 1;
- Visualizador de Eventos → Logs do Windows → Aplicativo, IDs 1002
  (travamento) e 1000 (falha), ou no PowerShell:
  `Get-WinEvent -FilterHashtable @{LogName='Application'; Id=1000,1002} | Where-Object Message -match 'FORNAX|python' | Format-List TimeCreated, Id, Message`;
- `C:\ProgramData\Microsoft\Windows\WER\ReportArchive`: pastas
  `AppHang_FORNAX…` ou `AppCrash_FORNAX…`.

## Registro de falhas nativas

Proposto nesta investigação e feito em 2026-12-22 (`core/session_log.py`),
sem o vigia de travamentos: ver a segunda investigação.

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

# Segunda investigação — 2026-12-22

## Relato

O problema voltou no mesmo computador, já na 1.4.1: o programa some da tela, sem
erro e sem travar. Segundo o relato, ao abrir de novo "estava tudo como antes",
o que pode querer dizer que o programa nunca fechou (ver
[Para quem relatar o problema](#para-quem-relatar-o-problema)). O computador é
antigo; não há registros dele. O Projeto ComSoc, de onde o FORNAX veio, nunca
teve o problema.

## O que se comprovou

As causas abaixo foram reproduzidas no programa compilado. **Não se sabe qual
delas é a do relato.**

### 1. Um clique a mais no X fecha o programa inteiro

Ao fechar o editor, a janela principal reaparece no mesmo lugar e tamanho
(`transfer_window_geometry`), em 20 a 50 ms, com o X exatamente embaixo do
cursor. Um segundo clique, de quem clica duas vezes ou acha que o computador
não respondeu, fecha o programa: sai com código 0, sem pergunta, sem registro e
sem deixar nada no Windows. No ComSoc o editor era uma janela menor sobre a
principal, e o clique a mais não tinha esse efeito.

Correção (decisão do usuário): `_confirm_close`, em
`features/workspace/main_window.py`, pergunta antes de fechar quando a tabela
tem dados e nos 3 segundos (`CLOSE_GUARD_MS`) depois de fechar o editor. O
prazo só começa quando a janela volta a responder, para valer também num
computador lento. Continuar no programa é o botão padrão e o do Esc. O
desligamento do Windows não passa por essa pergunta e não fica preso nela.

### 2. A memória enchia até o programa sumir

Quando a memória acaba, o Qt encerra o processo na hora: com um limite de
500 MB, o 1.4.1 sumiu depois de abrir o editor 8 vezes (código `0xc0000409`),
sem "Erro fatal" nem `crash_log.txt`. Havia dois acúmulos.

**Editores fechados.** Cada abertura do editor deixava 40 a 72 MB ocupados até o
programa encerrar. As ligações entre sinais do Qt e funções do Python seguram a
janela, e o coletor do Python não enxerga essas ligações. Correção: o editor é
destruído ao fechar (`_discard_closed_editor`, que já era usado nos modelos
protegidos). Logo depois, `gc.collect()` roda na thread da interface, porque os
ciclos do Python com objetos do Qt são destruídos na thread em que o coletor
roda, e o Qt proíbe isso fora da thread da interface.

**Gerações, só no programa compilado** (instalador do Windows, AppImage e
`.dmg`; o Flatpak roda o código-fonte, sem o Nuitka). Cada geração deixava cerca de 28 MB (6 cartões, neste
PC): 40 gerações levaram o programa de 189 MB para 1,3 GB. Pelo código-fonte isso não acontece, por isso os testes nunca mostraram. A origem é
um remendo que o Nuitka 4.0.7 injeta no PySide6 ao compilar: cada método ligado
a um sinal vai para uma lista (`_protected`) que nunca é esvaziada, e o método
segura o objeto dele, no caso o `RenderManager` com as imagens e os dados do
lote. O mesmo remendo ainda prendia 3 MB por editor, mesmo já destruído.

A lista não pode ser apagada. Ela compensa um erro do PySide 6.11.3
(`DynamicSlot::create`, em `libpyside/dynamicslot.cpp`): ao desfazer a ligação
com um método compilado de um objeto que não é `QObject`, ele solta uma
referência da função que nunca pegou. Num exemplo mínimo compilado, apagar a
lista derrubou o processo (`0xc0000005`). No FORNAX, a caixa de texto do editor
(`DesignerBox`) tem uma ligação desse tipo.

Correção: `core/compiled_slots.py` troca cada método guardado só pela função
dele. A contagem continua certa e o objeto fica livre. É chamado ao trocar de
gerador (`_replace_manager`, em `features/workspace/main_window.py`), ao
destruir o editor e ao fim de cada geração da linha de comando, porque o
servidor MCP gera várias vezes no mesmo processo. Os geradores de ladrilhos e
de organogramas, filhos da janela principal, agora também são destruídos.

Medido no programa compilado, com o cartão de aniversário de exemplo:

| Teste | Antes | Depois |
|---|---|---|
| 40 gerações de 6 cartões | 189 MB → 1,3 GB | 135 MB, estável (56 gerações) |
| 37 gerações de 60 cartões | não medido | 140 a 171 MB |
| Abrir o editor, limite de 500 MB (antes) e 350 MB (depois) | sumiu depois de 8 | 31 aberturas, 168 MB |
| 48 voltas de editor e geração | não medido | 158 → 199 MB, estável no fim |

### 3. Com o programa travado, um segundo FORNAX podia abrir

Não explica o relato, mas apareceu na mesma investigação. O FORNAX abre uma vez
só: a segunda abertura entrega o arquivo à janela existente e sai. A checagem
usava apenas o canal local (`QLocalServer`), e no Windows dois processos podem
escutar no mesmo nome. Três falhas, reproduzidas no programa compilado:

- Duas aberturas ao mesmo tempo, ou uma abertura com o programa ocupado por mais
  de 1 segundo, mostravam "Erro fatal".
- Com o primeiro programa travado, cada clique no ícone gastava 3 das 50
  conexões reservadas. No 17º clique elas acabavam, e um segundo programa
  completo abria, sobre a mesma biblioteca de modelos.

Correção em `core/app_instance.py`: um mutex do Windows (`CreateMutexW`) decide
quem é o primeiro, e a segunda abertura tenta por até 10 segundos
(`BUSY_TIMEOUT_MS`). Se o programa responder nesse prazo, recebe o arquivo; se
não, aparece "O FORNAX já está aberto, mas está ocupado". O Windows solta o mutex
quando o processo termina, mesmo numa queda, e o programa sempre pode ser reaberto.

### Descartados

- A janela ficar atrás das outras ao trocar entre o editor e a principal.
- `QThread` destruída ainda rodando (20 gerações seguidas).
- Acúmulo de memória ao trocar de modelo e na prévia.
- Muitas fontes instaladas (150 famílias) e tamanho da pilha do executável.
- O descarte do editor nos modelos protegidos (36 ciclos).

Não dá para conferir daqui o que é próprio do computador do relato: memória com
defeito, driver de vídeo, antivírus. Se o problema voltar, o `sessoes.log`
separa um fechamento de uma queda.

## Registro de sessões

`core/session_log.py`, na pasta de logs: `sessoes.log`, `queda_nativa.log` e o
marcador `sessao_aberta.txt`, que só existe com o programa aberto. As pilhas
são gravadas com `faulthandler`. No programa compilado, elas trazem o arquivo e
a função, mas a linha é só aproximada, e aparece a pasta de instalação. Conferido com uma queda provocada: a pilha foi
gravada, e a abertura seguinte apontou a sessão sem fechamento.

## Cópia recusada pelo Windows

Uma cópia feita logo depois de outra pode ser recusada (`0x800401d0`, área de
transferência em uso), porque o histórico do Windows (Win+V) ainda lê a
anterior. O Qt não tenta de novo nem avisa o programa, e colar em seguida não traz
nada. Medido neste PC, com o histórico ligado: até 100 ms entre as cópias, 17
falhas em 313; com 200 ms ou mais, nenhuma em 154. Uma pessoa dificilmente chega a
esse intervalo, então só os testes foram ajustados.

## Cuidado ao repetir os testes

**Memória se mede no programa compilado.** O código-fonte não mostra o que o
Nuitka prende. Repetir a medição ao trocar a versão do Nuitka ou do PySide: se o
remendo mudar de forma, `release_connected_objects` deixa de ter efeito, sem
erro nenhum. Medir a memória do processo ao longo de umas 30 gerações e 30
aberturas do editor, pelo controle local (`app gerar`, `app abrir_editor`).

O `deleteLater` só é atendido quando o controle volta ao laço de eventos
principal. Um roteiro que chama `processEvents` em laços aninhados mostra
janelas que parecem não ter sido liberadas. Usar `QTimer.singleShot` encadeado
dentro de `app.exec()`.

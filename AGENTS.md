# Orientações para trabalhar no FORNAX Forge

## Contexto confirmado

- O FORNAX Forge é um aplicativo desktop para criar modelos gráficos e gerar
  materiais personalizados em lote, com editor visual, tabela de dados, prévia
  e exportação em PNG e PDF.
- O projeto inclui frente/verso, imposição, biblioteca de modelos `.fornax`
  e recursos de organogramas. Consulte `README.md` e `docs/` para os detalhes
  atuais; confirme o comportamento no código quando necessário.
- O ponto de entrada do aplicativo é `main.py`.

## Continuidade entre conversas

- Não presuma acesso às conversas anteriores. Diferencie informações verificadas
  nos arquivos de decisões relatadas pelo usuário e de hipóteses ainda abertas.
- Ao retomar desenvolvimento, consulte este arquivo, o `README.md`, a documentação
  pertinente e o estado do Git. Preserve alterações existentes do usuário.
- Registre decisões duradouras e contexto necessário na documentação do projeto,
  incluindo seus motivos quando conhecidos. Não invente justificativas nem trate
  ideias em discussão como decisões aprovadas.
- Atualize estas orientações quando houver uma mudança confirmada que afete
  futuras sessões. Evite transformar este arquivo em transcrição de conversas.

## Decisões confirmadas pelo usuário

- **A planilha é limpa ao trocar de modelo e nunca é gravada em disco, por
  decisão de segurança.** O programa é usado em instituições públicas, por
  exemplo em boletins escolares: sem dados armazenados, não há o que vazar, e
  outra pessoa não reaproveita dados por acidente. Não tratar isso como defeito
  e não propor persistência da planilha.
- **O uso de IA é opcional, o canal local é automático** (2026-12-17).
  Ao abrir o FORNAX, programas da mesma conta podem controlá-lo, mesmo com
  a antiga preferência desmarcada. A opção saiu de Configurações a pedido do
  usuário. A automação deve cobrir tudo o que uma pessoa faz na interface.
- **Nada de restringir a IA como se fosse segurança** (2026-12-24). "A IA não é
  inimiga, ela só vai trabalhar no programa se for solicitado pelo usuário." Já
  aconteceu duas vezes sem pedido: a opção de ativar o controle e o modo que escondia
  a tabela. Não criar nem propor opção, modo, máscara ou aviso que limite o que a IA
  vê ou faz. O que vale para qualquer pessoa vale também para ela: a senha dos modelos
  protegidos, a confirmação dos lotes grandes e a de excluir um modelo.
- **O que dizer sobre os dados** (2026-12-24, na ajuda e no documento de privacidade).
  Deixar explícito que o FORNAX não coleta nem envia dados a ninguém, e não armazena os
  dados da tabela. O alerta é só para quem escolhe usar um assistente de IA: ele é
  outro programa e pode usar os dados da pessoa, o que não depende do FORNAX.
- Alterações no código só com pedido explícito. Em revisões, entregar análise e
  sugestões; escolhas incomuns podem ser intencionais.
- **Saída sempre a 300 DPI** (regra de segurança do usuário, não universal):
  a medida pedida tem de sair exata. Exemplo: o círculo de 12 cm impresso
  para ficar sobre um CD. Mudar a resolução já fez o programa errar as
  dimensões finais. Não oferecer resolução menor como saída para falta de
  memória; usar Ladrilhos, que mantêm as medidas.
- **Itens por folha: o bloco fica sempre no centro da folha** (2027-01-01) e não pode ser
  arrastado. A posição só serve nos Ladrilhos, para a divisão das folhas não cair em cima de uma
  parte importante. Antes, um arraste sem querer desalinhava o bloco e não havia como voltar; os
  modelos salvos assim também voltam ao centro, na prévia e na geração (`resolve_output_layout`).
  Vale para o organograma numa folha só, que ficava encostado no canto.
- **Folhas de etiquetas** (2027-01-01): terceiro modo em Configurar saída, com os códigos prontos
  e uma folha Personalizada. A arte se ajusta à etiqueta e pode girar. Sem margem de sangria nem
  marcas de corte neste modo. As folhas que a pessoa mede podem ser salvas e valem em todos os
  modelos: ficam no programa só o nome e as medidas. Nas redondas e nas de cantos arredondados, a prévia mostra o
  contorno, e a impressão é o retângulo inteiro em volta, para não sobrar linha branca. Regras, origem das medidas e o que falta conferir em
  [docs/ETIQUETAS.md](docs/ETIQUETAS.md). Aprovado pelo usuário para a 1.4.4.
- **PDF editável, só de um item por vez** (2027-01-02): **Arquivo → Salvar item em PDF editável…**
  e o botão direito na prévia. Textos, formas e imagens saem separados, para mudar em outro
  programa. Fica **fora da lista de formatos** de propósito: já havia dois PDFs ali, e a impressão
  continua só com a forma antiga, uma imagem por página, que sai igual em qualquer impressora.
  - **As assinaturas nunca entram**: nesse PDF, qualquer pessoa copiaria a imagem. O espaço fica
    em branco, e o aviso depois de salvar conta o motivo.
  - Não aparece nos organogramas, porque o PDF deles em "Gerar material" já tem textos de verdade.
  - Os outros dois passaram a se chamar **"PDF separado"** e **"PDF agrupado"**.
  - Código em `features/generator/editable_pdf.py` e `features/workspace/item_pdf.py`. Nos textos
    longos, `draw_document_lines` escreve só as linhas de cada folha: o corte do Qt apenas esconde
    as outras, e elas apareceriam ao editar. A transparência vai dentro de cada imagem
    (`_EditablePainter`), porque o LibreOffice Draw ignora a do Qt. Conferido no Draw com todos os
    modelos prontos; ele só troca a letra que falta no computador e ignora a transparência de textos.
- **Foco em computadores antigos** (10 a 15 anos): cartões e documentos até
  A4 têm de rodar liso neles. Formatos grandes (carômetros de organograma com
  centenas de pessoas) são raros.
- **Sem "Limite de exportação"** (2026-12-17, pedido do usuário): o teto em MP
  escolhido em Configurações saiu. Vale só a memória livre de verdade e o
  limite técnico por lado; se não couber, a mensagem orienta a fechar
  programas ou usar Ladrilhos.
- **Entrada no editor para iniciantes** (2026-12-17). Manter grandes e à
  vista os quatro botões de criação acima de Camadas. A ideia é que até quem
  nunca usou um computador encontre por onde começar. A lista de camadas e a
  ordenação dos campos da tabela são simples de propósito.
- **De onde vem o nome** (2026-12-30). Os projetos do usuário levam o nome de uma
  constelação, mais uma palavra que reforça uma característica do projeto: aqui, a
  constelação Fornax e *Forge*, a forja. O texto do Sobre é do próprio usuário: não
  resumir nem reescrever. Por ser longo, tem janela própria
  (`features/workspace/about_dialog.py`), que cabe em telas de 768 px de altura.
- **Tamanho dos botões e campos** (2026-12-30), igual no programa todo: botão **30**,
  campo ou lista **34**, controles da prévia **26**, e nada abaixo de **22**, a altura de
  "Habilitar link" e "Habilitar sombra" ("não aceito dimensões menores que aquelas"). As
  medidas ficam em `core/control_sizes.py`; não escrever a altura direto na tela.
  - O editor segue o mesmo padrão **em teste**: o usuário gostava de como estava e pode
    pedir a volta. Basta mudar `EDITOR_FIELD` (antes, os números tinham 30 e as listas, 32).
  - Embaixo da prévia, **Item** e **Impressão** são dois botões, como Frente e Verso, e os
    quatro têm o mesmo tamanho. Usar só "Impressão", nunca "Folha de impressão", também nos
    organogramas. Sem folha para mostrar, ele fica apagado, com o contorno visível.
  - Gerar material tem a largura de Editar modelo mais os três pontos, também em teste.
  - A folha de estilo da janela vence `setFixedSize`: era por isso que os tamanhos
    variavam. Usar `keep_fixed_size` (`core/themes.py`) ou dar a altura na própria folha.
    `tests/test_control_sizes.py` confere.
- **Luz em volta dos controles** (2026-12-30): as listas só acendem **com o mouse em cima**,
  nunca por estarem selecionadas. Os botões de ligar e desligar têm a luz a **60%** no
  programa todo, com o editor (`TOGGLE_STRENGTH`, em `core/backlight.py`); a borda não muda.
  Frente, Verso, Item e Impressão têm um corpo visível, para não parecerem um retângulo
  vazado ([docs/CONTRALUZ.md](docs/CONTRALUZ.md)).
- **Botões que ligam e desligam** (2026-12-30): todos com as cores de **"Habilitar link"**, em
  todos os temas. No Grafite, desligado é cinza e ligado é azul com borda dourada e letra clara.
  Vale para Frente, Verso, Item, Impressão, Margem de sangria, Marcas de corte, Itens por folha e
  Ladrilhos. As cores ficam em `TOGGLE_STYLE` (`core/themes.py`); `tests/test_toggle_colors.py`
  confere. Diferentes de propósito: a barra flutuante (tracinho no lugar da borda) e "Substituir",
  na importação, que é vermelho por apagar o modelo que já existe.
- **Todo botão amarelo acende igual** (2027-01-01): "Gerar material", "Salvar modelo", "Criar
  modelo", OK das janelas, "Continuar" do tutorial e "Concluir" da máscara. O botão fica sempre
  amarelo com letra preta; o mouse só traz uma **linha fina branca** e a luz branca atrás, a de
  "Editar modelo". No Grafite, a linha é `#EEF2F7`, porque a de "Editar modelo" some sobre o
  amarelo; nos outros temas, a cor é a mesma. Usar `install_primary_light` (`core/backlight.py`)
  e `PRIMARY_SHEET` (`core/dialog_buttons.py`). "Salvar modelo" e o escudo são um botão só: a
  linha e a luz contornam os dois, e a metade sob o mouse clareia, para mostrar qual será clicada.
  As **letras em brasa**, de 2026-12-30, saíram: o usuário não gostou. Não recolocar (o código
  está no commit `0a21f88`).
  A letra azul com o mouse em cima (`#2C59B0`, o negativo do dourado) foi testada e recusada.
  A letra de "Gerar material" tem 13 px, para dar mais destaque: 12, como nos outros botões,
  era pouco, e 14 ficou grande demais.
- **Perguntas com a cor da pergunta do X** (2027-01-01): "Deseja sair do editor?", depois de
  salvar, é igual a "Deseja fechar o FORNAX?": os dois botões escuros, e a linha azul
  marca a opção padrão (`style_equal_choices`, em `core/dialog_buttons.py`). Botão neutro
  usa `style_neutral`: sem ele, a luz do foco saía dourada e fraca, e parecia uma borda
  avermelhada. OK e "Sem proteção" continuam amarelos. `tests/test_same_button_pattern.py` confere.
- **AppImage compilado no Ubuntu 22.04** (2026-12-31), para abrir em mais versões do Linux
  Mint: do **Mint 21 e do Ubuntu 22.04 em diante**. Compilado no computador do usuário (Mint
  22.3), ele não abria no Mint 21. Para publicar, usar sempre `script_appimage_ubuntu.sh`;
  o motivo de não descer até o 20.04 está em [docs/RELEASE.md](docs/RELEASE.md). Quem está
  no Mint 20.3 usa o Flatpak.
- **Fechar o programa pede confirmação** (2026-12-22), em dois casos: quando a
  tabela tem dados preenchidos, porque eles se perdem, e nos 3 segundos depois
  de fechar o editor (eram 10; o usuário baixou, porque o prazo só começa quando
  a janela principal já responde). É "um passo adicional chato", mas evita
  fechamentos sem querer. Continuar no programa é sempre o botão padrão. Não
  tirar nem encurtar sem pedido.

## Versão 1.4.4 — branch `interface/texto-de-exemplo` — 2027-01-02

- O usuário quer que a 1.4.4 seja a **versão estável por mais tempo** e mandou juntar tudo nela:
  folhas de etiquetas, PDF editável, "Configurar saída" no tamanho da tela e o que está abaixo.
  No mesmo dia, mandou levar à `main` e lançar no GitHub com o AppImage e o Flatpak. Ele compila
  o instalador do Windows depois, a partir da `main`. O macOS segue na 1.4.1.
- **Tutorial confere duas vezes** antes de dizer que uma janela foi fechada sem terminar. O relógio
  às vezes olhava entre o OK e o salvamento, e a pessoa era mandada de volta ao passo anterior.
- **pypdf 7.4.2** (era 6.21.4), pela segurança. Os PDFs saíram iguais, ponto a ponto, nas duas
  versões.
- `main.py --help` e `-h` mostram a ajuda da linha de comando; antes, abriam o programa.

## Versão 1.4.4-alpha.3 — botões e folha centralizada — branch `interface/texto-de-exemplo` — 2027-01-01

- Ajustes pedidos pelo usuário ao usar a alpha.2.1. As regras que ficaram estão em "Decisões
  confirmadas": todo botão amarelo acende igual, perguntas com a cor da pergunta do X e itens
  por folha sempre no centro. Não teve release própria: saiu na 1.4.4.
- **Luz cortada.** Relato do usuário: ao salvar, a luz dos botões só aparecia nas laterais, com um
  recorte nas quinas. Era em todas as janelas com OK e Cancelar. Corrigido, junto com
  o Suporte, o tutorial, as páginas do rodapé e os botões de cantos do editor, que
  apareciam em branco. Motivos e regras em [docs/CONTRALUZ.md](docs/CONTRALUZ.md), "Luz cortada".

## Versão 1.4.4-alpha.2.1 — janela dentro da tela — branch `interface/texto-de-exemplo` — 2026-12-31

- A janela principal abria sempre com 1440 × 860 e, em 1366 × 768 (comum nos computadores
  antigos), escondia "Gerar material". Agora a primeira abertura usa esse tamanho ou o que
  couber na tela, no centro (`open_within_screen`, em `core/window_geometry.py`). Nas
  aberturas seguintes, o Qt já ajusta o tamanho salvo à tela, e o editor usa o da principal.
- Em telas menores que 1024 × 680, o tamanho mínimo da janela também diminui.
- Pré-release no GitHub a pedido do usuário, com o AppImage e o Flatpak. O número
  `-alpha.2.1` foi escolha dele, por ser só uma correção da alpha.2.
- **"Configurar saída" também abre no tamanho que couber** (decisão do usuário, 2027-01-02): são
  980 × 740 ou menos (`resize_within_screen`). Antes, em 1366 × 768, o OK e o Cancelar ficavam
  atrás da barra de tarefas.

## Versão 1.4.4-alpha.2 — padrão visual — branch `interface/texto-de-exemplo` — 2026-12-31

- Ajustes pedidos pelo usuário depois da alpha.1, quase todos em "Decisões confirmadas":
  janela Sobre com o texto dele, tamanhos e cores dos botões, luzes, letras em brasa em
  "Gerar material" e seta de girar que acompanha o canto do objeto.
- Tutorial, fase 1: um balão explica que a ordem da lista de campos é a das colunas da tabela.
- **Pré-release no GitHub** feita desta branch, a pedido do usuário, com o AppImage e o
  Flatpak. As notas destacam a compatibilidade com sistemas mais antigos: é o primeiro
  AppImage compilado no Ubuntu 22.04. O instalador do Windows ainda não foi compilado.

## Versão 1.4.4-alpha.1 — texto de exemplo — branch `interface/texto-de-exemplo` — 2026-12-24

- Ajustes pedidos pelo usuário ao conferir o tutorial da 1.4.3. A pedido dele, saíram como
  **1.4.4-alpha.1**, em pré-release no GitHub feita desta branch. Saiu com o instalador
  Windows; o AppImage e o Flatpak, da mesma tag, foram anexados em 2026-12-30. A `main` e a 1.4.3, a mais recente para o público, não mudaram. Ele ainda vai
  juntar pequenas correções e lançar a **1.4.4** com todos os pacotes. Saiu também o modo que
  escondia a tabela da IA (ver "Decisões confirmadas").
- O "-alpha.1" aparece no programa e no nome do instalador. O executável leva só `1.4.4`
  (`NUMERIC_VERSION`, em `core/version.py`), porque o Windows e o macOS só aceitam números.
- **Texto longo com texto de exemplo** (`core/long_text_field.py`). Antes, a pessoa
  escrevia `{texto}` na caixa e não tinha como ver se o recuo, os espaços ou o
  alinhamento ficaram bons. Agora a caixa marcada mostra três parágrafos que explicam
  a própria caixa, só no editor. Eles não são gravados nem vão para a tabela, a prévia
  ou a impressão. Houve uma etiqueta "Texto de exemplo" embaixo da caixa, e o usuário
  mandou tirar: poluía a arte, e o texto já se explica. Não recolocar.
  - A caixa é sempre o campo `texto_longo` ("Texto longo" na tela), no espaço da
    tabela que o texto longo já ocupava. A pessoa não digita esse campo.
  - **Modelos antigos não contam** (decisão do usuário, recurso recente): o que está
    escrito na caixa é ignorado e trocado pelo exemplo.
  - **Desmarcar devolve o que estava escrito**, também depois de salvar e abrir de
    novo (`flow_other_html`), para um clique sem querer não custar o trabalho.
  - **O começo da caixa é fixo, e o fim dela só marca a distância** até os blocos de
    baixo, como a data e a assinatura. Não empurrar esses objetos no editor: quando o
    exemplo passar por cima, reajustar as distâncias no modelo ou no tutorial.
- **Artes do tutorial maiores que a folha.** Mandar esticar uma imagem pequena
  ensinaria a fazer um trabalho feio. Os fundos das fases 2 a 9 têm 15% a mais que a
  folha, a 300 DPI (`backdrop`, em `tools/generate_tutorial_art.py`), e a pessoa
  diminui a imagem. O passo termina com a imagem nas beiradas, e não só cobrindo a
  folha.
- **Fase 8:** o papel vai para baixo da linha "Fundo das folhas" e só depois é
  trancado, porque uma camada trancada não muda de lugar. No lugar de digitar
  `{texto}`, a pessoa formata o texto de exemplo.
- **Aviso de resolução** no painel da imagem, abaixo de 150 DPI (`LOW_DPI`, o mesmo
  limite do "conferir" da IA). O texto diz "resolução abaixo da recomendada"; o usuário
  não quer dizer que a imagem "pode ficar borrada".

## Versão 1.4.3 — branch `interface/tutorial-novo` — 2026-12-24

- Pedido do usuário (2026-12-23): lançar como **1.4.3** o tutorial novo, o suporte, a
  revisão das traduções e o que está abaixo. Se tudo der certo, é a **versão final
  estável**: as próximas devem ser só correções de segurança. "Não quero deixar mais
  dívida técnica para frente." Pendência encontrada agora se resolve ou se leva a ele.
- Em 2026-12-24 ele pediu para juntar tudo na `main` e lançar. O Windows saiu primeiro;
  o AppImage e o Flatpak, da tag `v1.4.3`, foram anexados no mesmo dia. O macOS segue
  na 1.4.1.
- **Idioma na primeira abertura:** o do computador; fora de português, inglês e
  espanhol, inglês (`preferred_locale`, `core/i18n.py`). A escolha feita no programa
  vale sempre mais. A linha de comando e as respostas à IA continuam em português.
- **Instalador do Windows** nos três idiomas: pergunta qual, já com o do computador
  marcado. O FORNAX abre no idioma escolhido ali (`instalacao.ini`, ao lado do
  programa), enquanto a pessoa não escolher outro. Continua só o **`.exe`**, sem
  MSI (decisão do usuário).
- **Central de Ajuda traduzida:** 437 tópicos em 241 artigos, nos três idiomas. O
  português é o original. Artigo novo ou mudado precisa ser atualizado nos três
  ([docs/AJUDA_LOCAL.md](docs/AJUDA_LOCAL.md)); os testes barram o que faltar.
- **Modelos prontos traduzidos:** os textos ficam em `assets/templates/texts/` e entram
  na criação do modelo (`core/starter_texts.py`). O `.fornax` continua um só.
- **Arte do convite da fase 1** em três versões, geradas pelo usuário no Gemini
  ([docs/ASSET_PROVENANCE.md](docs/ASSET_PROVENANCE.md)).

## Tutorial interativo novo — branch `interface/tutorial-novo` — 2026-12-22

- Pedido do usuário: o tutorial antigo (37 etapas, 6 páginas só de texto) era
  "muito fraco e pouco intuitivo, muito conteúdo, ninguém vai ler". Refeito do
  zero em `features/tutorial/`. O usuário aprovou o resultado e, no mesmo dia,
  pediu para refazer o conteúdo: a folha branca com um nome no meio "não tem cara
  de cartão". A fase 1 tem 11 passos: novo modelo, arte de fundo, cadeado, texto,
  campo, tamanho e cor, salvar, colar nomes, prévia, dado faltando e gerar.
- **O convite de aniversário** (decisões do usuário): a pessoa parte da folha em
  branco e clica em Imagens, e o tutorial coloca a arte já no tamanho certo
  (`assets/templates/tutorial/convite-aniversario.jpg`, 148 × 105 mm a 300 DPI). A
  arte vem pronta e só falta a mensagem. O passo do cadeado apresenta as camadas.
  São **10 nomes** e a saída é **JPEG**, para gerar rápido nos computadores
  antigos (com 2 núcleos, 31 cartões por segundo contra 10 em PNG). No fim, os cartões
  surgem um a um, com o tempo real.
- Durante esses passos, o botão Imagens entrega a arte em vez de abrir a janela de
  arquivos (`ready_image`, no editor).
- **Regras para não voltar a crescer:** uma ação por passo e no máximo duas
  frases por balão; o tutorial percebe sozinho que a ação foi feita; toda ação
  tem "Fazer por mim". Explicação só no estritamente necessário (campos, caixas
  que somem e trechos opcionais), e mostrada com um resultado que muda na hora
  (`demos.py`, com a mesma função da geração).
- Pedido do usuário: o passo do tamanho e da cor apresenta a **barra flutuante
  como atalho** e o painel da direita como o outro caminho, e a pessoa trabalha
  onde preferir. Recurso novo que mude um destes passos precisa ser refletido
  no tutorial, que tinha ficado para trás.
- O tutorial confere a tela por um relógio de 100 ms. Não usar filtro de eventos
  no `QApplication`: em Python, ele passa por todos os eventos do programa e
  pesa nos computadores antigos.
- **Um filho nunca guarda a janela em um atributo** (`self._host = janela`).
  Diálogos e editores pertencem ao Python: ao soltá-los, o Qt destruía a janela
  no meio da destruição do próprio filho, e o programa caía sem aviso. Usar
  `parentWidget()`.
- **Nove fases, como em um jogo** (ideia do usuário; em 2026-12-22 ele mandou
  fazer todas, com liberdade para ajustar a lista): 1 convite de aniversário,
  2 cartão de Natal, 3 convite digital com link, 4 crachá com foto, 5 impressão
  dos crachás, 6 certificado, 7 boletim, 8 documento longo e 9 organograma.
  Ajuda > Tutorial interativo abre a janela das fases (`menu.py`), com as
  concluídas marcadas. Nenhuma fica trancada, para a pessoa voltar só ao que
  precisa. O programa guarda apenas os códigos das fases concluídas.
- **O que o usuário pediu para as fases:** cada nível dá **mais autonomia** (na
  2, a pessoa já escolhe o arquivo e ajusta a arte à folha); o que importa mais **se
  repete em todas** (tamanho, imagem, texto, salvar, colar e gerar), porque
  quase ninguém vê tudo no mesmo dia; o tamanho do documento é apresentado como a
  medida real em que ele sai; e o link nas imagens aparece.
- Como isso funciona no código (`features/tutorial/phase.py`): cada fase é uma
  lista de `Step`. O passo `known`, já ensinado antes, só diz o objetivo; a ajuda é
  "Mostrar onde" e, depois, "Fazer por mim". Os passos repetidos vêm prontos
  (`background_step`, `save_step`, `paste_step`, `generate_step`). Fase nova entra
  em `catalog.py`. Os testes barram balão com mais de duas frases.
- Ao procurar um objeto pelo número da camada, conferir também o tipo: o número de
  um objeto apagado é reaproveitado, até pelas alças da seleção.
- Os arquivos que a pessoa escolhe são copiados para a pasta de dados do programa
  (`materials.py`): no AppImage e no Flatpak, a janela de arquivos não enxerga a
  pasta de instalação. As artes das fases 2 a 9 e as fotos, de pessoas que não
  existem, saem de `tools/generate_tutorial_art.py` e não têm texto.
- **Defeitos antigos corrigidos no caminho:** Ctrl+1 e Ctrl+2 não faziam nada ao
  escrever na folha e nas células (`wrap_selection`); a prévia "Folha de impressão"
  não mostrava as fotos variáveis (o PDF saía certo); e as alças da foto recortada
  continuavam na tela depois de desmarcá-la.
- Em aberto: chamar "Imagem variável" de "Imagem dinâmica".
- **Nome repetido ao salvar:** o editor avisava que o nome já existia e não voltava
  a perguntar, e a pessoa não conseguia salvar. Agora pergunta de novo
  (`_ask_new_model_name`).
- O usuário aprovou a fase 1 ("ficou um ritmo muito bom"). As fases 2 a 9 aguardam a
  conferência dele.

## Suporte e sugestões — branch `interface/tutorial-novo` — 2026-12-23

- Pedido do usuário: um canal de suporte em Ajuda, com o e-mail já configurado.
  O endereço, `contact@leobelisario.com`, recebe também bugs e sugestões de
  **outros projetos dele**. Por isso o assunto sempre começa com
  `[FORNAX Forge]`, igual em todos os idiomas: serve de filtro. Não traduzir nem
  mudar esse começo.
- Ajuda > Suporte e sugestões… (`features/support/support_dialog.py`; textos do
  e-mail e relatório em `core/support.py`) tem quatro assuntos: erro, defeito,
  sugestão e outro. Pedido do usuário: cada um mostra um **guia curto** para a
  pessoa ajudar melhor. No erro, onde está o relatório para anexar; no defeito e
  na sugestão, como tirar um print da parte da tela.
- **O programa não envia nada sozinho:** isso exigiria um servidor ou uma senha
  dentro dele. Ele abre o e-mail pronto no programa da pessoa ou no Gmail. Muitos
  computadores não têm e-mail configurado e o sistema nem sempre avisa; por isso
  "Uso outro e-mail" mostra cada parte para copiar.
- O relatório junta os registros de falhas num arquivo na Área de Trabalho (no
  Flatpak, na pasta de saída), sem a pasta da pessoa, que traz o nome dela. O
  `app.log` fica de fora. **Nem o e-mail nem o relatório levam nada da tabela, de
  textos ou de nomes de modelos.** O guia do print lembra de conferir se não
  aparecem nomes, notas ou fotos.
- O aviso de erro fatal tem o botão "Relatar este problema", que vai direto ao
  guia do erro. A janela do menu não trava o programa, porque a pessoa precisa
  voltar às telas, inclusive ao editor, para tirar o print.

## Revisão das traduções — branch `interface/tutorial-novo` — 2026-12-23

- Pedido do usuário: conferir todo o código de tradução. O e-mail de suporte sai
  no idioma escolhido no programa, com o relatório junto; só o começo do assunto,
  `[FORNAX Forge]`, é igual nos três.
- **Todo texto que a pessoa vê passa por `tr()`**, inclusive mensagens de erro
  (`raise`), nomes automáticos de camadas e o final dos nomes de arquivos gerados
  (`_frente`, `_front`, `_anverso`, em `features/generator/pdf_naming.py`). Mais de
  400 mensagens de erro saíam sempre em português. `tests/test_i18n_catalog.py`
  barra texto sem `tr()` ou sem tradução.
- O texto dentro de `tr()` é fixo, e os valores entram depois, com `.format(...)`.
  Datas e números seguem o idioma: `decimal_text` (`core/i18n.py`).
- Módulos que não podem carregar o Qt usam `core/lazy_i18n.py`.
- **Botões do próprio Qt** (Cancelar, Fechar, janela de cores): o programa
  compilado não levava essas traduções. `copy_qt_translations`
  (`scripts/release_tools.py`) as inclui no pacote. Vale a partir do próximo
  instalador; conferir nele.
- Vocabulário. Espanhol: tratar por *usted*; modelo é *plantilla*, caixa de texto é
  *caja de texto*, quadro do organograma é *cuadro*, linha da tabela é *fila*. Inglês:
  *template*, *canceled*, *combined PDF*.
- Depois de mudar um `.ts` em `assets/translations/`, gerar o `.qm` com
  `pyside6-lrelease`.
- Continuam em português a linha de comando e as respostas à IA. Ajuda, instalador e
  modelos prontos foram traduzidos na 1.4.3 (ver acima).

## Versão 1.4.2 final — branch `ia/conferir-e-criar` — 2026-12-22

- **A 1.4.2 saiu duas vezes no mesmo dia, e vale a segunda** (decisão do
  usuário): a primeira foi "um release precoce, como se não tivéssemos que ter
  feito ele". Em vez de uma 1.4.3, o instalador, as notas e a tag `v1.4.2` foram
  substituídos. A tag passou de `b785403` para o commit da `main` com as
  ferramentas de IA e a conversão abaixo. Só Windows por enquanto; Linux e macOS
  seguem na 1.4.1. Quem instalou a primeira 1.4.2 precisa instalar de novo: o
  número é o mesmo.
- **Nome das camadas** (`core/layer_names.py`). O usuário viu assinaturas com
  nomes estranhos em Camadas. Não era a criptografia: era a conversão das pastas
  antigas, que troca o nome de cada arquivo por um código. A camada sem nome
  próprio mostrava o nome do arquivo. Agora a conversão e a importação guardam o
  nome original antes, e um código nunca vale como nome (`clear_internal_codes`,
  ao normalizar). Nos já convertidos, o nome se perdeu: a assinatura recebe o
  mesmo número da coluna dela na tabela de dados, para a pessoa não marcar a
  assinatura errada.
- **Cópia da pasta antiga** (`core/legacy_copy.py`, aprovada pelo usuário): a
  conversão apagava a pasta sem deixar cópia. Agora ela fica em
  `modelo.fornax.pasta-antiga.zip`, que "Importar modelos" abre. **Nunca num
  modelo protegido**, porque a cópia teria as assinaturas abertas; proteger
  depois apaga o ZIP. Se a cópia falhar, a pasta não é apagada.

## Ferramentas para IA — branch `ia/conferir-e-criar` — 2026-12-22

- Pedido do usuário, depois de uma conversa sobre o que tornaria o programa
  melhor para assistentes de IA: "pode criar e colocar no nosso programa do 1 ao
  5". São os cinco itens abaixo. Um sexto, um guia de bom gosto, ficou de fora.
  A pedido do usuário, foram à `main` e saíram na 1.4.2 final (ver acima).
- Uso e exemplos em [docs/CONTROLE_POR_IA.md](docs/CONTROLE_POR_IA.md).
  1. **Conferir** (`features/generator/model_check.py`): lista o que sairia
     errado, medindo cada linha com os mesmos cálculos da geração. Comando
     `conferir` e ação `conferir` do programa aberto. **É só para a IA, por decisão
     do usuário** (2026-12-22): houve um botão "Conferir" ao lado de "Gerar
     material", e ele pediu para tirar e deixar a tela como sempre foi. Não
     recolocar sem pedido.
  2. **Piores casos** (`worst_cases.py`): `previa --piores 6`.
  3. **Esconder a tabela da IA**: saiu na 1.4.2 e na 1.4.3 e foi **retirado** em
     2026-12-24, a pedido do usuário (ver "Decisões confirmadas"). Saíram a opção de
     Configurações, `--ocultar-dados` e `FORNAX_OCULTAR_DADOS`. Ficou o resumo das
     colunas (`core/column_summary.py`), que ajuda em tabelas grandes.
  4. **Operações que faltavam** (`edit_layout.py`, `edit_tables.py`,
     `edit_board.py`): posição relativa, alinhar, distribuir, tabelas e
     organogramas do zero. Os títulos dos blocos feitos por essas operações
     acompanham o bloco ao renomear e mudar de lugar.
  5. **Comparar com uma foto** (`reference_compare.py`): endireita a foto pelos
     quatro cantos, mede quanto falta mover cada camada e devolve as operações
     prontas. Sem bibliotecas novas (numpy e OpenCV deixariam o instalador
     maior). Não lê PDF nem funciona em organogramas.
- As ações `conferir` e `previa` do programa aberto rodam em fatias de 30 ms
  (`LongTask` em `features/workspace/live_control.py`), para a janela não parar
  em computadores antigos. Ação nova que demore deve fazer o mesmo.
- Nos testes, não usar `MagicMock` no lugar de um método de uma classe do Qt
  (`patch(...)` sem uma função): o PySide derruba o processo ao ligar um sinal a
  qualquer método dessa classe. Usar uma função comum.

## Versão 1.4.2 — fechamento sem aviso, 2ª investigação — branch `correcao/fechamento-acidental` — 2026-12-22

- O problema do amigo do usuário voltou na 1.4.1: o programa some da tela, sem
  erro e sem travar. Registro completo em
  [docs/TRAVAMENTOS_E_FECHAMENTOS.md](docs/TRAVAMENTOS_E_FECHAMENTOS.md).
  Causas reproduzidas aqui; ainda não se sabe qual delas é a dele.
  - **Clique a mais no X:** ao fechar o editor, a janela principal reaparece no
    mesmo lugar, com o X embaixo do cursor. O segundo clique fechava tudo sem
    perguntar. Corrigido com a confirmação acima (`_confirm_close` em
    `features/workspace/main_window.py`). O usuário preferiu perguntar a
    ignorar o X por 1 segundo: num computador lento, a pessoa clica de novo
    achando que apressa.
  - **Memória, nas gerações (só no programa compilado):** um remendo do Nuitka
    no PySide6 prendia para sempre todo objeto com um método ligado a um sinal,
    cerca de 28 MB por geração. `core/compiled_slots.py` solta os objetos.
    **Não apagar a lista do Nuitka**: ela compensa um erro do PySide, e sem ela
    o programa cai (motivo no próprio arquivo). Não ligar sinais a métodos de
    classes que não são `QObject` e foram criadas dentro de funções. Ao trocar
    a versão do Nuitka ou do PySide, medir de novo a memória **no compilado**.
  - **Memória, no editor:** cada editor fechado ficava na memória (40 a 70 MB)
    até o programa encerrar. Agora ele é destruído ao fechar
    (`_discard_closed_editor` em `features/editor/editor_window.py`), e
    `gc.collect()` roda em seguida na thread da interface: ciclos do Python
    com objetos do Qt não podem ser desfeitos numa thread de geração.
    Quem guardar referência ao editor deve soltá-la no sinal `closed`.
- **Registro de sessões** (`core/session_log.py`): `sessoes.log` diz se o
  programa foi fechado ou caiu, e `queda_nativa.log` guarda as pilhas de
  falhas do Qt ou do Windows. Nada do que foi digitado é gravado.
- Testes que fecham a `MainWindow` com a tabela preenchida precisam de
  `_discard_without_prompt = True`; sem isso, ficam esperando a pergunta.
- **Um programa só, com espera** (`core/app_instance.py`). O FORNAX já abria uma
  vez só, e a segunda abertura passa o arquivo para a janela que já existe. Mas
  duas aberturas juntas, ou o programa ocupado, mostravam "Erro fatal", e com
  ele travado o 17º clique abria um segundo FORNAX inteiro. Agora um mutex
  do Windows garante um só, e a segunda abertura espera até 10 segundos antes de
  avisar que o programa está ocupado.
- **Testes no Windows:** a suíte passa sem falhas também aqui. O `offscreen` não
  achava fontes; `tests/run_tests.py` agora indica a pasta de fontes do Windows.
  Com a janela real, rodar com `-j 1`, porque as janelas disputam o foco e a
  área de transferência (e o que a pessoa tinha copiado se perde). Para copiar
  num teste e colar em seguida, usar `copy_text` (`tests/qt_waiting.py`).
- A pedido do usuário, saiu como **1.4.2** (depois substituída, ver acima), só com o
  instalador Windows por enquanto. Em 2026-12-22 ele pediu para levar a branch à
  `main`.

## Versão 1.4.1 — branch `documento/fundo-e-predefinicao` — 2026-12-18

- Partiu da `main` (1.4.0) para três problemas relatados pelo usuário depois
  do lançamento. A pedido do usuário, foi para a `main` como **1.4.1**, com
  release no GitHub. Saiu primeiro só com o instalador Windows; os pacotes
  Linux (AppImage e Flatpak) foram anexados depois à mesma release.
- **macOS** (2026-12-21, pedido do usuário): duas correções visuais só para o
  Mac, o título das janelas de mensagem e os rótulos "Salvar em" e "Formato"
  cortados ([docs/MACOS.md](docs/MACOS.md)). O `.dmg` foi anexado à release
  1.4.1 e sai de um commit da `main` posterior à tag, que não foi movida: o
  Windows já tinha saído dela, e nada muda nas outras plataformas.
- **Régua "Fundo das folhas"** (desenho aprovado pelo usuário). Nos textos
  longos, a lista de Camadas tem uma linha arrastável: o que fica abaixo
  dela se repete em todas as folhas, no mesmo lugar. Antes, só contava como
  fundo o que cobria a página inteira. A caixa do texto corrido fica sempre
  acima. Trazer para a frente e enviar para trás agem dentro de cada lado,
  como no organograma. Nos modelos existentes, a régua começa onde o fundo
  já estava (escolha do usuário), para saírem iguais.
  - A régua fica em `flow_background_top`, no documento; a regra está em
    `flow_roles` (`core/text_flow.py`).
  - Na linha de comando, é a operação `fundo_das_folhas`. Detalhes em
    [docs/GUIA_MODELOS_FORNAX.md](docs/GUIA_MODELOS_FORNAX.md).
- **Predefinição nos textos longos** (defeito crítico): a geração desligava a
  imposição nesses modelos e saía a folha inteira, sem as margens. Agora cada
  folha do texto entra na folha de impressão, na geração e na prévia
  (`flow_page_items` em `features/generator/renderer.py`). Ladrilhos também
  seguem as folhas do texto. A prévia da janela de exportação mostra a
  primeira folha (`_painted_card` em `features/generator/tiled_document.py`);
  antes, pintava o modelo inteiro e o texto cobria a data e a assinatura.
  Cartões e organogramas foram conferidos e estavam certos.
- **Imagens dos modelos sem `QImageReader` sobre `QBuffer` do Python.** Com
  uma geração ou prévia rodando, essa leitura trava o programa: a thread
  segura uma trava do Qt e espera o Python, e a outra segura o Python e
  espera a trava. Use `decode_image_bytes` (`core/image_bytes.py`), que
  aplica a orientação EXIF. O defeito existia desde a primeira versão.
- Linha de comando: depois de gerar, espera as threads do gerador
  terminarem; antes, o processo podia fechar com o código 134.
- **Fechamentos sem aviso no Windows** (relato de um amigo do usuário,
  investigado em 2026-12-18; registro completo em
  [docs/TRAVAMENTOS_E_FECHAMENTOS.md](docs/TRAVAMENTOS_E_FECHAMENTOS.md)).
  O 1.4.0 instalado travou de vez numa geração em PDF, pelo `QBuffer` acima:
  é uma causa provada. A pedido do usuário, corrigiu-se o resto do padrão (exame
  das imagens ao abrir o modelo e captura de tela do controle por IA) e a
  janela parada por segundos na geração de PDF (pypdf em no máximo 2 threads,
  migração da pasta de dados uma vez por processo e `app.log` em lotes). O
  total de threads não foi limitado: no PNG ele acelera a geração. Ainda
  há paradas na geração de PDF ao repintar a janela: `QPainter.drawImage` num
  `QPdfWriter` segura o GIL enquanto comprime cada cartão. Gravar essas
  páginas sem o `QPainter` foi proposto e aguarda decisão do usuário.
  - **Segunda causa provada, só na 1.4.0:** o coletor de lixo desfaz a
    contraluz antes do controle, que ainda lhe manda eventos; o
    `AttributeError` abria "Erro fatal" em laço aninhado até estourar a
    pilha, e o programa sumia sem aviso. Corrigido com a guarda `_ready` em
    `core/backlight.py` e com o aviso de erro que não se empilha e não abre
    janela fora da thread da interface (`features/workspace/main.py`).
    Objetos Python com métodos chamados pelo Qt (filtros, efeitos, `paint`)
    devem tolerar atributos já limpos.
  - **Nunca** usar `QImageReader`, `QImageWriter` nem `QImage.save/load` com
    `QBuffer` ou outro `QIODevice` criado pelo Python. Pelo caminho do arquivo
    não há problema.
  - O roteiro `tools/diagnostico_travamentos.py` repete os testes. O usuário
    quer repeti-los no Linux e no macOS em oportunidade futura.
  - Registro de falhas nativas com `faulthandler`: feito em 2026-12-22 (ver
    acima).

## Interface Grafite — 2026-12-17, lançada na 1.4.0 em 2026-12-18

- `interface/grafite-fornax` partiu de `documento/texto-adaptativo` em
  `0845829`. Começou como teste só no computador. Em 2026-12-18 o usuário
  aprovou o resultado e pediu para levá-la à `main` e lançar a **1.4.0
  oficial** (sem pré-release), com AppImage e Flatpak. O instalador Windows
  da pré-release de 10/12 saiu da release por estar desatualizado (decisão
  do usuário). Os instaladores Windows e macOS da 1.4.0 foram compilados
  depois e anexados à mesma release.
- O usuário aprovou a direção visual do editor e pediu o mesmo tratamento
  na tela inicial e nos menus, preservando os fluxos. A paleta experimental
  e o contorno da folha são compartilhados em `core/themes.py` pelas funções
  `graphite_sheet` e `paint_paper_shadow`. A disposição dos controles é comum
  aos temas. Em painéis estreitos, a barra da tabela e a área de saída ganham
  uma linha para manter os comandos legíveis.
- Os menus das duas janelas usam `MENU_STYLE` em `core/themes.py`. Informações
  do modelo, senha, tabela e bloco compartilham
  `style_form` em `core/dialog_buttons.py`. Em `QMessageBox`, estilizar os
  componentes individuais durante `Polish`. Trocar a folha da janela nesse
  momento faz o Qt recriar a grade enquanto ela ainda está em uso.
- A barra de texto procura espaço livre até a pessoa escolher manualmente
  uma ancoragem. O exemplo de campo no painel vazio é uma dica visual,
  sem adicionar campos ao modelo.
- **Marinho misturado ao Grafite** (2026-12-17, pedido do usuário): o tema
  Marinho (`dark`) saiu. O Grafite ficou com os escuros dele (fundos,
  painéis, campos, bordas, rolagem, tela) e com os claros e destaques do
  Marinho (texto, ícones, dourado, seleção, perigo, sucesso, alças). O
  laranja fixo do Grafite (botões principais, Salvar modelo, nome FORNAX
  FORGE, barra de progresso) virou o dourado; o azul claro do foco ficou.
  Quem tinha o Marinho salvo abre no Grafite (`RETIRED_THEME_IDS` em
  `core/themes.py`). Botões de 34 px passaram a 30 px; os campos seguem
  com 34 px.
- Contraluz (`core/backlight.py`): luz atrás do controle sólido, contornando
  a borda, que acende em 400 ms. Aprovada no seletor de modelo e em
  Frente/Verso (dourado). O usuário quer levá-la aos botões que já marcam o
  estado pela borda, com a cor dessa borda, em fases conferidas por ele.
  Roteiro e regras: [docs/CONTRALUZ.md](docs/CONTRALUZ.md). Fases 1 a 3
  aplicadas, aguardando conferência; a barra flutuante fica sem a luz.
  Estendida a todos os temas, inclusive os criados, com as cores de cada
  um (nos claros, um halo suave); o Grafite ficou igual. Aguarda a
  conferência do usuário: [docs/CONTRALUZ_TEMAS.md](docs/CONTRALUZ_TEMAS.md).

## Último direcionamento do usuário — 2026-12-07

- Trabalho autorizado na branch `seguranca/cli-e-qt`: atualização de
  dependências (Qt 6.11.3, pypdf 6.21.4, cryptography 50.0.2), motor de geração
  sem janela (`features/generator/job.py`), linha de comando
  (`features/cli/`, [docs/LINHA_DE_COMANDO.md](docs/LINHA_DE_COMANDO.md)) e
  execução paralela dos testes (`tests/run_tests.py`).
- Também autorizados, para PCs antigos de instituições públicas (meta: sair de
  ~5 para 10–12 cartões/s sem mudanças arriscadas): limite de cópias na
  interface e na linha de comando (1.000 por linha; confirmação acima de 2.000
  itens; recusa acima de 10.000, em `features/generator/job.py`), PNG com
  compactação 25 (`features/generator/png_output.py`: mesmos pixels, ~3x mais
  rápido, arquivos ~20% maiores) e mais threads em PCs de 2 a 4 núcleos
  (`generation_thread_count` em `features/generator/manager.py`).
- Avaliado e mantido como está: troca de tema (~0,5 s, quase todo dentro do
  Qt), montagem do PDF agrupado (sequencial; leitura antecipada não ganhou nada
  por causa do GIL) e abertura do programa (~1 s).
- Próxima etapa discutida, ainda não aprovada: rotina de testes no GitHub (CI).
  Edição de modelos, MCP e controle do programa aberto entraram na 1.3.1.

## Versão 1.3.0 — 2026-12-08

- As branches `seguranca/cli-e-qt` e `interface/editor-profissional` foram
  levadas à `main` como versão **1.3.0** (`core/version.py` e `instalador.iss`).
- Manifesto Flatpak: `skip` dos ambientes e saídas locais na cópia do projeto e
  `--share=ipc` (recomendado com X11). `docs/LINHA_DE_COMANDO.md` entra nos
  pacotes.

## Versão 1.3.1 — controle por IA — 2026-12-08

- Pedido do usuário: "liberdade total para agentes de IA", com tudo testado,
  pacotes AppImage/Flatpak e release no GitHub. O build Windows fica com ele.
- Linha de comando ganhou criação e edição de modelos em mm
  (`features/cli/editing.py`, `authoring.py`, `saving.py`): `criar`, `editar`,
  `desfazer` (restaura o `.bak` de cada gravação), `documento`/`aplicar`
  (JSON interno), `importar`, `excluir --confirmar`, `exemplos`, `fontes`,
  `operacoes`. Modelo protegido só é regravado com a senha e no mesmo modo.
- Servidor MCP via stdio (`main.py mcp`, `features/cli/mcp_server.py`), com
  ferramentas geradas do parser da CLI; senha só por variável de ambiente.
- Controle do programa aberto (`features/workspace/live_control.py`, comando
  `app`): na 1.3.1, exigia ativação no menu. Na experiência de 2026-12-17,
  inicia automaticamente e segue restrito à conta do usuário. A planilha continua só em
  memória. Documentação: `docs/CONTROLE_POR_IA.md`; ajuda UI-20.

## Versão 1.3.2 — correção do Windows — 2026-12-08

- Ao validar o build Windows da 1.3.1, o MCP corrompia acentos: com stdio
  redirecionado, o Python do Windows usa cp1252. A CLI agora fixa UTF-8 na
  entrada e na saída (`_use_utf8_stdio` em `features/cli/app.py`). O usuário
  pediu para lançar como **1.3.2**. O instalador Windows saiu primeiro; os
  pacotes Linux 1.3.2 (AppImage e Flatpak, da tag v1.3.2) foram anexados à
  mesma release em 2026-12-08, após a suíte completa passar no Linux.
- No Windows, os testes rodam com `QT_QPA_PLATFORM=offscreen`. As falhas que
  vinham só do ambiente (fontes, symlink sem privilégio, integração Linux)
  foram resolvidas na 1.4.2.
- Build Windows: venv limpo `.venv-windows-build` com
  `requirements/windows-py313-build.lock`, MSVC 14.5 e Inno Setup 6.

## Versão 1.3.3 — macOS — 2026-12-08

- A branch `plataforma/macos` foi para a `main` como **1.3.3**, com release no
  GitHub só com o `.dmg` do macOS (Apple Silicon, macOS 14.6+).
- Decisão do usuário: **não haverá pacotes 1.3.3 para Windows e Linux.** Fora
  do Mac, a 1.3.3 só corrige um caso raro de renomear modelo no Windows e o
  isolamento dos testes; a 1.3.2 funciona igual. Os pacotes dessas plataformas
  voltam na próxima versão com mudança para elas. As notas da release dizem isso.
- Depois da tag, `183804c` corrigiu `set_process_name` (`core/macos.py`), que
  quebrava `test_qt_bootstrap` no Linux; o programa instalado não era afetado.

## Versão 1.3.4 — temas e editor — 2026-12-09

- A branch `interface/temas` foi para a `main` como **1.3.4**, com release no
  GitHub com AppImage e Flatpak. O Windows (build do usuário) e o macOS ficam
  na 1.3.2 e na 1.3.3 até serem compilados; as notas dizem isso.
- Girar pelo canto (pedido do usuário em 2026-12-09, entrou na mesma 1.3.4:
  tag e pacotes refeitos, release editada): fora dos cantos do objeto
  selecionado, depois da alça verde, o cursor vira seta curva e arrastar gira
  em volta do centro (`features/editor/rotation_drag.py`). Decisões do
  usuário: **Shift no objeto prende de 15° em 15°; no campo, Shift continua
  fino** (no canvas Shift restringe; nos campos muda a precisão). A ponta e o
  desenho de linha com Shift passaram de 45° para 15°. Giro livre (duas
  casas, as do campo); com Magnetismo, gruda em 0/90/180/270° a até 2°; Esc
  desfaz o giro. **Vários objetos giram como conjunto** em volta do centro da
  seleção, também pelo campo e pelos botões de 90° (antes cada um girava no
  lugar). Ângulo discreto ao lado do cursor durante o giro. A seta curva segue
  a diagonal do canto e gira com o objeto (2026-12-30): no superior direito, uma
  ponta vai para a esquerda e a outra para baixo. A área é filha
  do objeto, mas o editor decide o clique e o cursor antes dos objetos
  (`_rotation_zone_event`), para um vizinho à frente não a cobrir.
- **Formato das notas de release** (decisão do usuário): o que a X.Y.Z
  corrige; resumo das correções X.Y.Z anteriores; principais novidades da X.Y
  e resumo das X.(Y-1) até X.0; por último, visão geral da versão X. Não
  focar só na última versão. Detalhes em [docs/RELEASE.md](docs/RELEASE.md).

## Versão 1.4.0 (pré-release) — texto corrido — 2026-12-10

- Branch `documento/texto-adaptativo`. Começou local e experimental; depois
  dos primeiros testes, o usuário pediu correções e um **pré-release 1.4.0**,
  com o GitHub atualizado "do jeito padrão". Por isso a branch foi enviada,
  a tag `v1.4.0` ficou nela, e a release está marcada como pré-release (Linux:
  AppImage e Flatpak). Em 2026-12-18 foi à `main` junto com a interface
  Grafite e virou a 1.4.0 oficial (ver acima).
  **Enquanto a 1.4.0 não for lançada oficialmente, tudo o que sair em
  pré-release é teste da própria 1.4.0** (decisão do usuário): não há 1.4.1
  antes do lançamento. Assim, a 2ª leva (tipos de modelo, tabela dos textos
  longos, fonte em pt e o resto abaixo) saiu em 2026-12-10 na mesma
  pré-release: a tag `v1.4.0` foi movida para o novo commit, e os pacotes
  Linux e as notas foram refeitos.
- Correções da mesma leva, pedidas pelo usuário:
  - Recuo da primeira linha durante a edição: o editor oculto do painel
    (`txt_content`) devolvia uma cópia sem fontes por cima do texto. Agora
    o recuo não mexe nele.
  - `apply_state` preserva a seleção durante a edição.
  - Tamanho da fonte na barra flutuante: prévia a cada passo, Esc desfaz.
  - Prévia com a coluna do texto corrido vazia: corrigida a recursão infinita.
  - Parágrafos colados (Writer, Word, navegador) viram quebras na célula.
  - O campo Fx e a célula em edição colam só texto, negrito, itálico,
    sublinhado e parágrafos (`paste_into_text_editor`). As cores e os fundos
    da origem deixavam letras pretas e um "destaque" preso na tabela.
- Depois do pré-release, a pedido do usuário (2026-12-10):
  - **Acentos no Linux:** o AppImage saía sem os plugins de método de
    entrada do Qt (compose e IBus), e as teclas mortas não formavam
    acentos. `qt_plugin_families` (`scripts/release_tools.py`) inclui
    `platforminputcontexts` no Linux. O plugin do teclado virtual é tirado
    depois da compilação, porque falta a biblioteca dele.
  - **Barra superior do editor:** em telas pequenas, a barra quebra em duas
    ou mais linhas, em vez de rolar (`features/editor/toolbar_flow.py`).
    Ela só quebra nos separadores, para os grupos ficarem juntos, e as
    linhas saem equilibradas.
  - **Arrastar imagens para o canvas** (PNG/JPG locais): cada imagem solta
    vira **sempre uma imagem nova**, nunca substitui outra (decisão do
    usuário); para tirar uma foto, exclui-se a imagem
    (`features/editor/image_drop.py`).
  - **Guias com Magnetismo** (pedido do usuário): a guia puxada da régua já
    gruda durante o arraste. Ela e a guia movida usam os alvos e as opções do
    Magnetismo dos objetos (`guide_targets`/`snap_guide` em
    `features/editor/smart_guides.py`). Antes, a guia movida só grudava na
    página, mesmo com o Magnetismo desligado.
- **Tipos de modelo** (decisão do usuário, 2026-12-10): "Novo modelo" abre
  três botões grandes — **Cartões, certificados e diplomas**, **Textos
  longos** (nome preferido a "Documentos", que também se fazem nos cartões) e
  **Organogramas** — e depois a galeria do tipo, com "Voltar". Cada tipo é
  **travado** (sem conversão, por enquanto) e o editor mostra só as
  ferramentas dele: texto corrido só em textos longos, verso só em cartões,
  organograma só em organogramas. O tipo fica no documento (`model_type`,
  `core/model_types.py`) e é validado em `validate_model_document`; modelos
  antigos são classificados pela estrutura e recebem o tipo ao abrir. Linha de
  comando: `criar --tipo`, `exemplos` e `inspecionar` mostram o tipo; `aplicar`
  e `--base`/`--exemplo` não trocam o tipo. Novo exemplo de texto longo:
  `praise-reference` (Fornax Corporation, fictícia).
  - **Não há campos fixos** em lugar nenhum: os campos (`{cidade}`, `{dia}`...)
    são sempre criados pela pessoa. A exceção é o campo `texto_longo`, da caixa
    do texto longo (2026-12-24, ver acima).
  - **Tabela de dados dos textos longos** (decisões do usuário): em cima, a
    tabela de sempre com **uma linha só** para os campos comuns; embaixo, uma
    área grande para o texto da caixa adaptativa (negrito, itálico e
    sublinhado; colar mantém só isso). Por baixo, ele continua sendo uma
    coluna (oculta) da mesma linha, então geração, prévia, cópia e
    controle por IA não mudam (`features/spreadsheet/long_text.py`). O texto
    **continua lá depois de gerar**; o botão **Limpar** fica onde ficam os de
    adicionar/excluir linhas. Imagens variáveis e prévia: como sempre.
  - **Cópias só nos cartões** (`allows_copies`): textos longos e organogramas
    saem uma vez e se imprimem quantas vezes quiser. No organograma, uma linha
    vazia continua reservando a posição no bloco.
  - **Aviso antes de descartar** texto digitado e não gerado ao trocar de
    modelo ou fechar (`ask_discard_long_text`); releituras da biblioteca não
    perguntam. Nada é gravado em disco. Controle por IA: `selecionar_modelo`
    recusa (`unsaved_text`) sem `"descartar": true`; `planilha_definir` aceita
    uma linha só.
  - Entrada de dados dos organogramas: o usuário ainda não decidiu. Mostrar o
    tipo na biblioteca: "podemos experimentar" (ler cada modelo é lento, e os
    protegidos não abrem sem senha).
- **Tamanho da fonte em pt de verdade — formato 7** (decisões do usuário,
  2026-12-10): o "pt" das caixas de texto era desenhado a 96 por polegada num
  canvas de 300 (o 12 do Word era 37,5 no programa; as tabelas já usavam o pt
  de verdade). Agora o texto é montado a 300 por polegada, como nas tabelas
  (`text_device` em `core/text_layout.py`), e o tamanho aceita decimais
  (passo 0,5; digitar 12,16 guarda 12,16). Caixa nova: **12 pt**.
  - Segurança pedida pelo usuário: o número do formato (`schema_version` 7,
    e não a versão do programa) decide a conversão. Formato 6 ou menor é
    convertido **na memória** ao abrir (× 0,32, `core/text_units.py`), uma vez
    só; o arquivo só muda quando a pessoa salva. Na primeira gravação, o
    original fica em `modelo.fornax.antes-1.4.bak`, com a regra do `.bak`
    (aumentar a proteção ou trocar a senha não deixa cópia aberta ou com a
    senha antiga). O arquivo registra `saved_with_version` (só informação).
    As versões 1.3.x recusam o formato 7.
  - Prova: `tests/test_text_points.py` compara pixel a pixel o desenho antigo
    (num processo à parte: o cache de fontes do Qt mistura os dois caminhos)
    com o novo. Único desvio conhecido: margens de parágrafo em px diferentes
    de zero (o Qt só guarda inteiros), até 0,13 mm, só em HTML escrito à mão
    ou colado em versões antigas. Detalhes em
    [docs/GUIA_MODELOS_FORNAX.md](docs/GUIA_MODELOS_FORNAX.md).
- Pedido original: referências elogiosas e documentos parecidos, com texto
  longo que continua em várias folhas. Discutiu-se plugin, e concluiu-se que
  o recurso é geral e vai no programa.
- Decisões do usuário: o modelo tem **uma página**; uma caixa de texto é
  marcada como **adaptativa** (só uma por modelo) e define as margens de cima
  e de baixo das folhas (as laterais vêm da própria caixa). As folhas seguintes
  repetem **só o fundo**. O **cabeçalho nunca se move**; tudo o que está
  abaixo da caixa acompanha o fim do texto mantendo as distâncias do modelo.
  Sem rodapé. A última folha tem **pelo menos 2 linhas** antes da data e da
  assinatura (mais linhas não têm problema); folha nova só quando falta espaço
  para a assinatura. Quando é preciso ajustar, três ajustes vão **juntos**:
  folhas com menos linhas (corpo encolhido por igual em cima e embaixo, a
  última folha começa na mesma altura e não é centralizada), entrelinha um
  pouco maior e mais espaço entre parágrafos. Apertar só quando muito
  necessário e no máximo 10% ("texto apertado soa mal feito"). Texto colado
  mantém só negrito, itálico e sublinhado; o resto vem do modelo.
- Implementação: `core/text_flow.py` (medição, folhas e ajustes; as faixas
  de cada ajuste são constantes no topo), `row_page_renderers` em
  `features/generator/renderer.py` (número de folhas por registro) e o
  espaço entre parágrafos (`paragraph_spacing`, em linhas) em
  `core/text_layout.py`. Imposição e modo híbrido ficam desligados nesses
  modelos. Na caixa adaptativa, cada quebra de linha da planilha vira
  parágrafo. Ajuda (UI) ainda não escrita: esperar a validação do usuário.

## Branch `interface/temas` — 2026-12-08

- Pedido do usuário: temas mais fiéis, editar e excluir temas criados e troca
  de tema mais rápida. Aprovou o plano inteiro; vai testar e pedir ajustes.
- Desempenho: **não usar `QApplication.setStyleSheet`**. Trocar a folha do
  aplicativo refazia o estilo de todos os widgets e depois os de folha própria
  de novo (0,70 s por troca com o editor aberto). As regras comuns
  (`WINDOW_TEMPLATE` em `core/themes.py`) vão na folha de cada janela
  principal via `themed_window`; a troca caiu para ~0,19 s. Usar `palette()`
  no QSS não serve: o Qt congela essas cores ao aplicar o estilo.
- Texto sobre cor (`on_accent`, `on_danger`) é escolhido pelo contraste da
  WCAG (`readable_on`), não pela claridade HSL, que punha texto branco no
  dourado do Marinho (2,2:1). `on_accent` só vale sobre `accent`.
- Os temas do programa definem todas as 32 cores (antes herdavam as de
  "excluir" do Marinho). O editor (`features/workspace/theme_dialogs.py`)
  mostra todas, agrupadas por onde aparecem, com cores calculadas
  (`DERIVED_COLORS`), botão Automático e avisos de contraste. Temas do
  programa não são editáveis nem apagáveis; os criados podem ser editados,
  renomeados e excluídos.

## Branch `plataforma/macos` — 2026-12-08

- Pedido do usuário: o programa deve rodar nativamente no Linux, no Windows e
  no macOS; no Mac, o ícone do Dock deve ter o tamanho dos outros e parecer
  nativo. Detalhes e motivos em [docs/MACOS.md](docs/MACOS.md).
- Ícone do macOS gerado do SVG por `tools/generate_macos_icon.py` (grade da
  Apple); `application_icon_path` escolhe o ícone por plataforma. O `.icns`
  fornecido pelo autor foi substituído pelo gerado.
- `core/macos.py`: nome "FORNAX Forge" na barra de menus e atalhos escritos
  com ⌘ (aplicado em `tr()` e na ajuda). Sair e Sobre com papel nativo; os
  outros itens de menu em `NoRole`.
- Testes: `FORNAX_SETTINGS_DIR` isola as preferências (no Mac e no Windows as
  nativas ignoram HOME/APPDATA e eram as reais) e `TMPDIR` fica no caminho real.
- Renomear modelo compara arquivos com `samefile` (links e discos que ignoram
  maiúsculas). Memória disponível no macOS pela API Mach.
- Limitação conhecida: o CoreText registra a Inter ExtraBold como 900; só o
  negrito da planilha muda no Mac, e o material gerado é igual.

## Branch `interface/editor-profissional` — 2026-12-07

- Criada a partir de `seguranca/cli-e-qt`, com liberdade total dada pelo
  usuário para reajustar a interface; ele testa e pede rollback do que não
  gostar. Só vai para a `main` depois de tudo concluído.
- Ícones: conjunto próprio aprovado pelo usuário, gerado por
  `tools/generate_icons.py` (não usar mais ícones de terceiros).
- Qt 6.11.3: `QAbstractSpinBox` com folha de estilo e `NoButtons` fica com o
  campo de 1 px. Usar `hide_spin_buttons` (`core/spinbox_buttons.py`), nunca
  `ButtonSymbols.NoButtons` direto.
- Editor: sem faixa de título; nome do modelo na barra superior; seleção e
  zoom na barra inferior; Alinhar, menu do botão direito e frente/trás.
- Aprovados e feitos: espaçamento entre letras, Distribuir, guias
  inteligentes com botão Magnetismo (preferência do programa, não do modelo),
  cores recentes e destaque na tabela de dados de textos que não cabem no
  modelo (calculado em memória, nunca gravado). Rejeitados pelo usuário:
  QR code gerado, maiúsculas/minúsculas automáticas, ponta de seta,
  degradê e espelhar imagem.
- **Medidas sempre em mm, nunca em px** (decisão do usuário): o programa é para
  impressão e para iniciantes. Tamanho de fonte segue em pt; % e ° valem.
- Campos numéricos do editor: `compact()` em `features/editor/frontend.py`
  (valor à esquerda, unidade em cinza, sem setinhas) com a faixa serrilhada de
  arraste abaixo (`core/value_scrub.py`): onde há faixa, dá para arrastar;
  4 setas por lado; dica padrão "Arraste para ajustar"; Shift no arraste =
  10x mais lento, Shift nas setas do teclado = passo x10; um campo pode ter
  passo próprio de arraste (`scrubStep`): a rotação anda 0,5° e, com Shift,
  0,05° (pedido do usuário em 2026-12-08; antes pulava de 1° em 1°), com duas
  casas e a largura de X/Y/L/A, como a opacidade ao lado; o cursor some e
  volta ao ponto de partida (arraste além da tela; no Wayland para na borda).
  O usuário preferiu a faixa sem bolinha (slider com marcador descartado).
  Não criar campos com setinhas.

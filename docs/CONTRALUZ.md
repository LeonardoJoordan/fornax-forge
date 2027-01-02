# Contraluz nos botões — roteiro de aplicação

Experimento do tema Grafite (branch `interface/grafite-fornax`, 2026-12-17).
O usuário aprovou o efeito no seletor de modelo e em Frente/Verso da prévia
e quer levá-lo, como padrão, aos **botões que já indicam o estado mudando a
cor da borda**. Outros usos (campos, painéis, listas) ficam para depois e
precisam de nova aprovação.

## O efeito

`core/backlight.py`, função `install_backlight`. A luz nasce atrás do
controle sólido e contorna a borda, como num eclipse. Fica mais forte rente
à borda, some em ~7 px, acende em 400 ms e apaga em 240 ms. Aparece em todos
os temas (`BACKLIGHT_THEMES = None`; ver
[CONTRALUZ_TEMAS.md](CONTRALUZ_TEMAS.md)). Testes:
`tests/test_backlight.py`. Custo: ~0,1 ms por repintura com a luz acesa.

**A cor da luz é a cor que a borda já usa naquele estado.** Não inventar
cores nem mudar intensidade, curva ou tempo sem pedido do usuário.

| Estado no QSS do botão | Parâmetro |
|---|---|
| `:checked` / `:pressed` → `border-color: @accent@` | `active='accent'` (padrão) |
| `:hover` | padrão `HOVER_LIGHT` (mais clara que a borda, para aparecer) |
| `:focus` → `border-color: #78B8FA` | `focus='#78B8FA'` |
| `:hover` só muda o fundo | `hover=None` |
| `border-radius: 10px` | `radius=10` (padrão 5) |

Papéis do tema (`'accent'`, `'danger'`, `'success'`...) são lidos a cada
desenho e já incluem os ajustes de `graphite_sheet`. Cor fixa só quando o
QSS usa cor fixa (`'#78B8FA'`). O foco só acende quando vem do teclado
(Tab), mesmo que o QSS mostre a borda também ao clicar.

**Mudanças pedidas pelo usuário em 2026-12-30**, que valem mais que o
histórico abaixo:

- **Listas (`QComboBox`) só acendem com o mouse em cima.** Antes ficavam
  acesas enquanto selecionadas, inclusive ao abrir o programa. Vale para as da
  tela inicial e a de tamanhos do editor. Depois do clique, a borda também
  volta ao normal; só com o Tab ela mostra a linha, sem luz
  (`[keyboardFocus="true"]` no QSS).
- **Botões de ligar e desligar com a luz a 60%** (`TOGGLE_STRENGTH`), em todos
  os estados, inclusive no editor, no ímã e nas páginas. O programa reconhece
  esses botões sozinho. Só a luz muda, nunca a borda. Frente, Verso, Item e
  Impressão chegaram a ficar com 40%. As cores são as de "Habilitar link"
  (`TOGGLE_STYLE`, em `core/themes.py`).
- **Itens por folha e Ladrilhos** deixaram o verde e usam essas mesmas cores,
  com o visto. **Margem de sangria e Marcas de corte** acendem também com o mouse,
  e o painel desenha a luz deles (`host=`), porque o grupo a cortava nos lados.

**Em 2027-01-01**, também a pedido do usuário:

- **"Gerar material" voltou à contraluz**, no lugar das letras em brasa, que
  ficaram só nas versões 1.4.4-alpha.2 e alpha.2.1. Com o mouse, o fundo não
  muda: aparecem a linha fina branca e a mesma luz de "Editar modelo"
  (`HOVER_LIGHT`).
- **Todos os botões amarelos seguem esse padrão** (`install_primary_light`):
  "Salvar modelo" com o escudo, "Criar modelo", OK e os outros que confirmam, o
  "Continuar" do tutorial e o "Concluir" da máscara. O foco pelo Tab, que era
  creme, ficou igual.
- **Botões neutros com a linha e a luz azuis no foco** (`style_neutral`, em
  `core/dialog_buttons.py`). Antes a luz do foco era a dourada, fraca e sem
  linha, e em "Continuar editando" parecia uma borda avermelhada.

## Regras

1. **Só botões.** Nunca `QFrame`, painel, grupo ou área de rolagem: o efeito
   passaria a valer para todos os filhos. `QFrame#pageButton`
   e `QFrame#compact` ficam de fora. Exceção: um botão dividido em metades, como
   "Salvar modelo" com o escudo (`QFrame#saveButtonGroup`), que acende inteiro;
   as metades não podem ter efeito próprio.
2. **Não tocar em widgets que já têm efeito.** `install_backlight` levanta
   `ValueError` nesses casos; não contornar removendo o efeito antigo.
   Conhecidos: em `features/editor/properties.py`, `chk_proporcao`,
   `btn_restore`, `btn_rot_minus_90`, `btn_rot_plus_90` e `chk_link`
   (`QGraphicsOpacityEffect`); em `features/editor/floating_bar.py`, os
   separadores e as áreas de encaixe.
3. **Só botões cujo estado aparece na borda.** Ficam de fora os que só
   trocam o fundo (`layerAction`, `QFrame#bar > QPushButton:hover`), os de
   borda lateral (`QPushButton#section`) e os de borda transparente sem mudança de cor.
4. **Folga para a luz.** Ela sai ~8 px do botão. Se o pai cortar a luz
   (margem menor), usar `host=` com um bloco que tenha folga; não mexer em
   margens ou layout. Nos botões das janelas (OK, Cancelar, Salvar...) isso é
   automático desde 2027-01-01 (ver "Luz cortada", no fim).
5. **Instalar onde o botão é criado**, depois de `setCheckable` e do estilo.
   Para muitos botões iguais, uma função auxiliar no próprio arquivo.
6. **Uma fase por vez.** Ao fim de cada fase: `tests/run_tests.py` completo,
   commit próprio e a lista do que foi aplicado e do que ficou de fora (com o
   motivo). O usuário confere a tela antes da fase seguinte.

## Fases

**Fase 1 — botões de alternância (marcado = borda `@accent@`).**

- `features/editor/properties.py` (~linha 181): botões quadrados do painel
  de propriedades, exceto os da regra 2.
- `features/editor/floating_bar.py` (~linha 170): botões da barra flutuante
  de tabela.
- `features/editor/frontend.py` (~linha 105): `QFrame#bar > QPushButton`
  marcáveis da barra superior, com `hover=None` (o hover deles só muda o
  fundo).
- `features/generator/tiling_panel.py` (~linhas 449 e 464): `_mode_button`
  com `active='success'` (até 2026-12-30); `_option_button` com o padrão.
- `features/workspace/import_models_dialog.py` (~linha 66): botões marcáveis.

**Fase 2 — os quatro botões de criação do editor** (`insertAction`,
`features/editor/frontend.py` ~linha 58, `radius=10`). São a entrada dos
iniciantes (decisão em `AGENTS.md`): conferir com o usuário antes.

**Fase 3 — botões de diálogo** (`core/dialog_buttons.py`): neutro (`hover`
padrão), cancelar (`active='border_strong'`, `focus='#78B8FA'`), principal do Grafite
(`focus='#FFE1C9'`). Os de `QMessageBox` são estilizados durante `Polish`;
ler a nota sobre isso em `AGENTS.md` antes. Também os botões do tutorial
(`features/tutorial/coach_marks.py`).

**Depois, só com aprovação:** botões genéricos das janelas
(`QPushButton:hover` de `features/workspace/frontend.py` e
`features/editor/frontend.py`), `QToolButton#dataRailToggle`, campos e
outros temas.

## Situação (2026-12-17)

Fases 1 a 3 aplicadas a pedido do usuário, ainda sem a conferência visual dele
e sem commit. Ficaram de fora:

- **Barra flutuante** (`features/editor/floating_bar.py`, botões e menus de
  alinhamento): `tests/test_table_floating_drag.py` exige que a barra e os
  botões não tenham efeito, e com a luz os testes de pintura incremental
  (`tests/test_editor_paint_updates.py`) acusaram diferença de pixels.
- Botões de link e restaurar, que usam `QGraphicsOpacityEffect`.
- Botão de página (a borda é do `QFrame`), seções (borda lateral), botões
  sem marcação (amostras de cor, ações de máscara) e os genéricos das janelas.
- Cancelar dos diálogos: no Grafite a borda do hover é `#636F83`, não a de
  perigo; a luz segue a borda.

Depois, a pedido do usuário: toda a barra superior do editor (inclusive o
ímã, com a luz no grupo) e a proporção do documento. Botão que também esmaece
usa `setOpacity` da própria `Backlight`. Os de alinhamento de texto ficam em
layouts sem widget em volta: **um contêiner da altura do botão corta a luz**.

Também a pedido: luz de hover mais visível (0,8, azul claro) e nos quatro
ícones das Camadas.

Tela inicial (também a pedido): barra do modelo, navegação da prévia, pasta e
"Gerar material", botões da tabela de dados, inclusive dos textos longos.
Ficaram de fora a faixa que recolhe a tabela, os menus e as listas.

Lista aberta do seletor de modelo: `BacklightDelegate` (cores claras do
"Editar modelo", como o seletor fechado; mesmos tempos dos botões, luz dentro da faixa do item). Só essa lista, para o usuário testar.

O mesmo vale para as listas de Formato, Predefinição e Item (fechadas e
abertas).

Editor: lista de tamanhos do documento (`backlitList` em `configure_editor_combo`)
e menu de Elementos (`BacklightMenu`), com o mesmo comportamento das listas
da tela inicial.
Botões de página do rodapé: luz no grupo (página + menu), como no ímã, e no
"+". O seletor ganhou folga lateral (`PAGE_GLOW`), descontada nas contas de
`FooterSaveAlignment`.

Faixas justas (2026-12-17): o botão de sombra e os de orientação da página
perdiam a luz em cima e embaixo, porque a faixa em volta tem a altura deles.
Com `install_backlight(..., host=contêiner)`, quem desenha a luz é o
contêiner, que tem folga, e o layout não muda. O contêiner pinta o conteúdo (como
imagem) e depois a luz, recortada no formato do botão: a faixa em volta dele
tem fundo e cobria a luz nas laterais. Todos os botões largos desse
estilo (`centered_toggle_button`: link, restaurar original, sombra, contorno,
imagem variável, máscara) recebem a luz do bloco onde estão. Link e restaurar
perderam o efeito de opacidade próprio: dentro do bloco com a luz, eles
ficavam em branco. Indisponíveis, ficam com a aparência de desativados.

Demais temas: aplicados em 2026-12-17, aguardando a conferência do usuário
(situação em [CONTRALUZ_TEMAS.md](CONTRALUZ_TEMAS.md)).

## Luz cortada (2027-01-01)

O usuário viu a luz recortada nos botões ao salvar um modelo: só nas laterais,
com um corte nas quinas. A faixa dos botões das janelas (`QDialogButtonBox`) tem a
altura deles, e o Qt corta o que passa dela. Acontecia em **todas** as janelas com
OK e Cancelar.

- `install_backlight` reconhece essa faixa e a usa como `host`. Ela é transparente:
  a luz vai por baixo, e o texto dos botões fica idêntico ao de antes.
- Várias dessas janelas são criadas pelo próprio Qt. O programa guarda uma
  referência à faixa (`_button_boxes`) até o Qt a destruir; sem isso, o Python solta
  os objetos com a janela aberta, e a luz some.
- **Um botão com luz própria dentro de um bloco `host` fica em branco**, sem ícone.
  Acontecia no editor, em "Cantos do contorno" e no cadeado dos quatro cantos, nas
  formas e nos blocos do organograma. Eles agora usam o mesmo `host`.
- Mesma correção nos botões do Suporte, no botão de continuar do tutorial e nas
  páginas do rodapé do editor.
- `tests/test_light_not_cut.py` confere os quatro lados e os botões em branco.

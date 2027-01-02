# Contraluz nos demais temas — plano de execução

Plano para levar a contraluz, que hoje só existe no Grafite, aos outros
temas: Carbono (`carbon`), Marinho (`dark`), Rosé (`rose`), Claro (`light`)
e os temas criados pelo usuário. O comportamento a copiar é o do Grafite,
aprovado pelo usuário em 2026-12-17. Leia também
[CONTRALUZ.md](CONTRALUZ.md): regras gerais e histórico.

## Situação — executado em 2026-12-17

Passos 0 a 5 feitos; falta a conferência visual do usuário. O restante deste
arquivo é o plano como foi seguido.

- Decisões do usuário: **D1, D2 e D3 aprovadas como propostas** (halo suave
  na cor do tema nos claros; cores do próprio tema; temas criados recebem a
  luz sozinhos).
- Os papéis `glow_*` estão em `_GLOWS` (`core/backlight.py`). O cancelar
  dos diálogos usa `glow_cancel`, que resolve os dois casos sem reinstalar o
  efeito. O confirmar usa `install_primary_light` desde 2027-01-01.
- `LIGHT_THEME_GAIN = 1.6`. A 2 px de um controle aceso, a diferença para o
  fundo é de 23 a 43 níveis nos outros temas (23 a 36 no Grafite).
- Grafite: as seis capturas saíram iguais, pixel a pixel, às de antes. Suíte:
  1.207 testes, sem falhas.

## Antes de começar

1. **Commit do estado atual.** Perguntar ao usuário se quer um commit local
   (sem enviar ao GitHub) do trabalho do Grafite, ainda sem commit. Isso
   garante um ponto de retorno. Não usar `git stash` para comparar versões
   sem restaurar em seguida.
2. **Decisões.** Perguntar ao usuário D1, D2 e D3 (abaixo) numa pergunta só,
   com as propostas como recomendadas. Não começar o passo 1 sem as
   respostas.

## O que existe no Grafite

**O motor** está em `core/backlight.py`:

- `install_backlight(widget, active=, hover=, focus=, radius=)`:
  botões e combos fechados. A luz fica atrás do
  controle, aparece em 400 ms e some em 240 ms. O foco só acende quando vem
  do teclado. Um grupo `QFrame` com a propriedade `active` também acende
  (ímã, botões de página).
- `BacklightDelegate(cor, combo, line=)`: listas abertas dos combos. O item
  apontado ganha linha e luz que aparecem aos poucos, sem fundo.
- `BacklightMenu(pai, color=, line=)`: o mesmo, para um `QMenu` (menu de
  Elementos).
- **Onde a luz liga:** `BACKLIGHT_THEMES = ('graphite',)`. O valor é lido
  por `Backlight.lit_theme`, `lit_lists()` e `_combo_popup_style`
  (`features/editor/frontend.py`).
- **Cores:** `_color(valor)` aceita um papel do tema (`'accent'`) ou um
  hexadecimal. `HOVER_LIGHT = '#96ACCC'` é a luz clara de hover.

**Onde está aplicada:**

| Área | Arquivos |
|---|---|
| Editor | barra superior, botões de criação, Camadas, alternâncias do painel (`_light_toggle`, `square_control`), alinhamento, ímã, lista de tamanhos do documento (`backlitList`), menu de Elementos, botões de página e "+" |
| Tela inicial | seletor de modelo, Editar modelo, ⋮, Frente/Verso, navegação da prévia, pasta, Gerar material, Criar modelo, Desbloquear, combos Formato/Predefinição/Item com listas |
| Tabela de dados | `features/spreadsheet/frontend.py`, `long_text.py` |
| Diálogos e tutorial | `core/dialog_buttons.py`, `transfer_dialog.py`, `import_models_dialog.py`, `tiling_panel.py`, `coach_marks.py` |

## O que hoje só funciona no Grafite

**A. Cores fixas nas chamadas.** O valor da coluna "Grafite" tem de
continuar igual; a última coluna é a proposta para os outros temas (D2):

| Onde | Parâmetro | Grafite | Outros temas |
|---|---|---|---|
| `core/backlight.py` `HOVER_LIGHT` (padrão de `hover` em tudo, seletor, combos, listas, menu, Gerar material) | hover / active | `#96ACCC` | `glow_hover` (ver passo 1) |
| `features/workspace/frontend.py:294` Frente/Verso | active | `#E2B254` | `accent` |
| `features/workspace/frontend.py:294` Frente/Verso | hover / focus | `#96ACCC` | `glow_hover` |
| `features/workspace/frontend.py:715` Criar modelo | active | `#EC8940` | `accent` |
| `features/workspace/frontend.py:715` Criar modelo | hover / focus | `#FFB477` / `#FFE1C9` | `accent_hover` |
| `core/dialog_buttons.py:282` confirmar | active | `#EC8940` | `border_strong` (borda de `:pressed` em `ACCEPT_STYLE`) |
| `core/dialog_buttons.py:282` confirmar | hover / focus | `#FFB477` / `#FFE1C9` | `accent_hover` |
| `core/dialog_buttons.py:284` cancelar | hover | `HOVER_LIGHT` | `danger` (borda de `:hover` em `CANCEL_STYLE`) |
| `core/dialog_buttons.py:284` cancelar | focus | `#78B8FA` | `accent` |
| `features/editor/frontend.py:1204` botões de criação | focus | `#78B8FA` | `accent` |

**B. QSS só do Grafite.** Sem estas regras, os outros temas pintam fundo
e borda por cima da luz:

| Regra no Grafite | Arquivo | Equivalente nos outros temas |
|---|---|---|
| `QListView#workspaceComboOptions[backlit="true"]::item:selected/:hover` sem fundo nem borda | `GRAPHITE_DETAILS`, `features/workspace/frontend.py` | a mesma regra no `STYLE` comum |
| `QMenu#shapeMenu::item:selected { background: transparent; }` | `_GRAPHITE_DETAILS`, `features/editor/appearance.py` | a mesma regra no `STYLE` do editor |
| `QComboBox#documentSizePreset:hover/:focus/:on` com borda `#636F83` | `_GRAPHITE_DETAILS`, `features/editor/appearance.py` | `@border_strong@` |
| combos do topo e da saída com borda `#636F83` em `:hover/:focus/:on` | `GRAPHITE_DETAILS`, `features/workspace/frontend.py` | `@border_strong@` |
| Gerar material `:hover` com borda `#EEF2F7` (era `#96ACCC` até 2027-01-01) | `GRAPHITE_DETAILS`, `features/workspace/frontend.py` | `@border_strong@` |

Já prontos para todos os temas:

- `COMBO_POPUP_BACKLIT` (listas do editor), via `_combo_popup_style`;
- `lightToggle` e `QFrame#pageButton:hover`, no `STYLE` do editor;
- a borda de hover dos botões da tabela, no `STYLE` da tabela.

## Regras

1. **O Grafite não muda.** Capturar antes (passo 0) e comparar no fim
   (passo 5). Qualquer pixel diferente no Grafite é defeito.
2. **Nenhuma cor fixa fora do Grafite.** Nos outros temas, toda cor vem de
   papéis do tema. Assim os temas personalizados funcionam sozinhos.
3. **Não criar papéis novos no JSON dos temas** nem mexer no editor de
   temas (`features/workspace/theme_dialogs.py`). As cores da luz são
   calculadas.
4. **Mesmo comportamento em todos os temas:**
   - linha nítida com luz atrás, na cor da borda do estado;
   - 400 ms para acender e 240 ms para apagar;
   - foco só pelo teclado;
   - nas listas e menus, sem fundo, só a linha e a luz.
5. **Não mudar posições nem tamanhos.** Exceção: os itens das listas com
   luz ganham 4 px em cima e embaixo, como no Grafite.
6. **Valem as regras de [CONTRALUZ.md](CONTRALUZ.md):**
   - um efeito por widget (para esmaecer, `setOpacity` da `Backlight`);
   - um contêiner da altura do botão corta a luz;
   - a barra flutuante fica sem efeito (`tests/test_table_floating_drag.py`).
7. **Experimento local:** não enviar ao GitHub. Commit só se o usuário
   pedir.

## Decisões do usuário (perguntar antes do passo 1)

- **D1 — temas claros (Rosé e Claro).** Luz clara não aparece sobre fundo
  claro.
  - Proposta: nesses temas, a luz de hover usa `border_strong` e funciona
    como um halo cinza suave; a de ativo usa a cor do papel. As duas com um
    ganho de intensidade ajustado nas capturas.
  - Alternativa: sem luz nos temas claros, só a linha.
- **D2 — cores dos outros temas.** Proposta: a última coluna da tabela A.
  - O dourado de Frente/Verso vira `accent`.
  - O "branco" (seletor, combos, listas, menu, Gerar material) vira
    `glow_hover`.
  - O laranja do botão principal vira `accent` / `accent_hover`.
- **D3 — temas personalizados.** Proposta: recebem a luz automaticamente,
  pelas regras de tema claro ou escuro (`is_light_theme` em
  `core/themes.py`).

## Passos

Cada passo termina com a suíte completa
(`.venv/bin/python tests/run_tests.py`) passando.

### 0. Referência do Grafite

Script numa pasta temporária da sessão (fora do projeto). Gerar capturas,
com o método de "Como capturar":

1. editor com uma caixa de texto selecionada;
2. editor com duas páginas e o mouse numa página;
3. menu de Elementos aberto com o mouse em "Círculo";
4. lista de tamanhos aberta com o mouse em "A3";
5. tela inicial com o mouse em "Editar modelo", "Gerar material", Formato
   e um botão da tabela;
6. lista do seletor de modelo aberta com o mouse num item.

Guardar as imagens para o passo 5.

### 1. Papéis de luz (`core/backlight.py`)

- Em `_color`, aceitar papéis só da luz. São resolvidos conforme o tema
  atual:

  | Papel | Grafite (igual a hoje) | Tema escuro | Tema claro (D1) |
  |---|---|---|---|
  | `glow_hover` | `#96ACCC` | mistura 50% de `border_strong` e `text` | `border_strong` |
  | `glow_feature` | `#E2B254` | `accent` | `accent` |
  | `glow_primary` (saiu em 2027-01-01) | `#EC8940` | `accent` | `accent` |
  | `glow_primary_hover` (saiu em 2027-01-01) | `#FFB477` | `accent_hover` | `accent_hover` |
  | `glow_primary_focus` | `#FFE1C9` | `accent_hover` | `accent_hover` |
  | `glow_focus` | `#78B8FA` | `accent` | `accent` |

  Os papéis `glow_*` servem para as cores da tabela A que no Grafite são
  fixas. Onde a tabela A pede um papel comum (`border_strong`, `danger`),
  use-o direto.
- **Tema claro:** decidir com `is_light_theme(theme_manager().current['colors'])`.
  Nos temas claros, multiplicar a intensidade por uma constante nova (por
  exemplo `LIGHT_THEME_GAIN`). Isso vale em `Backlight.draw` e em
  `paint_item_light`. O valor sai das capturas do passo 5.
- **`HOVER_LIGHT`:** passa a valer `'glow_hover'`. Manter o nome: as
  chamadas não mudam.
- **Desempenho:** `_color` é chamada a cada desenho, então deve continuar
  barata. Se calcular a mistura pesar, guardar o resultado por tema e limpar
  em `theme_manager().changed`.
- **Testes novos** em `tests/test_backlight.py`:
  - no Grafite, cada papel devolve exatamente a cor da tabela;
  - em `dark` e em `light`, devolve cores derivadas do tema.

### 2. Trocar as cores fixas das chamadas

- Aplicar a tabela A, trocando cada hexadecimal pelo papel `glow_*`
  correspondente.
- Onde o Grafite e os outros temas pedem papéis diferentes (por exemplo,
  o cancelar), escolher o papel conforme `theme_manager().theme_id ==
  'graphite'` no momento da instalação. Também reinstalar
  (`install_backlight` de novo no mesmo widget) em
  `theme_manager().changed`. O mais simples é um papel `glow_*` que já
  resolva os dois casos: prefira assim.

### 3. QSS equivalente

- Aplicar a tabela B nos `STYLE` comuns, com `@papéis@`.
- Conferir que as regras do Grafite continuam ganhando: elas vêm depois.
- As regras de lista e menu sem fundo só devem valer quando a luz estiver
  ligada no tema. Com `BACKLIGHT_THEMES = None` (passo 4), valem sempre.

### 4. Ligar em todos os temas

- `BACKLIGHT_THEMES = None`.
- Atenção: `install_backlight(..., themes=BACKLIGHT_THEMES)` lê o valor
  padrão quando o módulo carrega. Mudar a constante no código basta; não
  alterá-la em tempo de execução.
- **Testes a atualizar:** `test_only_lit_in_the_chosen_themes` e
  `test_light_shows_outside_the_border_and_not_in_other_themes`. A luz
  passa a aparecer em todos os temas.
- **Teste de tema personalizado:** `theme_manager().select('custom-' + 32
  dígitos hex, data)`, com as cores de um tema claro.

### 5. Verificação

- **Capturas:** repetir as do passo 0 em `carbon`, `dark`, `graphite`,
  `rose`, `light` e num tema personalizado.
- **Grafite:** comparar pixel a pixel com o passo 0. Precisa sair igual.
- **Outros temas:** medir 2 px fora de um controle aceso; a cor tem de
  diferir do fundo de forma visível. Ajustar `LIGHT_THEME_GAIN` até os
  temas claros ficarem visíveis sem pesar.
- **Usuário:** mostrar as capturas de cada tema antes de encerrar.
- **Suíte completa.**

## Como capturar

- **Ambiente:** `QT_QPA_PLATFORM=offscreen`, com `FORNAX_SETTINGS_DIR` e
  `HOME` numa pasta temporária. Trocar o tema com
  `theme_manager().select(id)` antes de criar a janela. A `MainWindow` relê o
  tema salvo ao abrir: nela, chamar `select` de novo depois de criá-la.
- **Mouse simulado num botão:** `botao.underMouse = lambda: True` e
  `botao.update()`. `setAttribute(WA_UnderMouse)` não funciona, porque o Qt
  limpa o atributo. Esse método acende a luz, mas não aplica o `:hover` do
  QSS: a borda de hover só aparece com o mouse real.
- **Esperar a luz:** ~0,5 s repetindo `app.processEvents()`,
  `janela.repaint()` e `time.sleep(0.01)`.
- **Lista aberta:**
  1. `combo.showPopup()`;
  2. `QTest.mouseMove(view.viewport(), view.visualRect(indice).center())`;
  3. esperar;
  4. capturar `combo.view().window()`.
- **Menu:**
  1. `menu.popup(...)`;
  2. `QTest.mouseMove` no centro de `menu.actionGeometry(acao)`;
  3. `menu.setActiveAction(acao)`;
  4. esperar;
  5. capturar `menu.grab()`.
- **Botões de página:** `w.add_model_page()` cria a segunda página.

## Armadilhas já encontradas

- `tests/test_editor_paint_updates.py` acusa diferença de pixels quando a luz
  cai sobre o canvas.
- `QMessageBox` só pode ser estilizado durante `Polish` (nota em
  `AGENTS.md`).
- Lista de tamanhos: o recuo do item em `COMBO_POPUP_BACKLIT` compensa a
  folga da luz. "Quadrado — 100 × 100 mm" já saía cortado antes da luz.
- Seletor de páginas: a folga `PAGE_GLOW` é descontada em
  `FooterSaveAlignment`. Não mexer nessas contas.

## Fora do escopo

- Barra flutuante, demais listas e menus do editor, campos numéricos,
  menus da barra superior e faixa que recolhe a tabela.
- Botões com `QGraphicsOpacityEffect` próprio: link e restaurar.

Só com novo pedido do usuário.

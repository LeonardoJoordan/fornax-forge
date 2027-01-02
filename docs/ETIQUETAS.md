# Folhas de etiquetas

Modo **Etiquetas**, em Arquivo → Configurar saída, pedido pelo usuário em 2027-01-01. Antes,
ele conseguia o mesmo ajustando o formato da arte e a posição à mão, o que um leigo não faria.

## Regras

- Dois botões: **Folhas prontas** e **Personalizada**. A prévia ao lado mostra a folha montada.
- As folhas prontas ficam numa **tabela** (código, por folha, largura, altura e papel), com a
  busca pelo código ou pela quantidade de etiquetas. Pedido do usuário (2027-01-01): a lista
  anterior juntava tudo numa linha só, e ficava "gigante" e desalinhada. Não voltar a ela.
  - Vale uma busca de cada vez: digitar o código solta a quantidade, e vice-versa. As duas
    juntas esconderiam a folha procurada. Filtrar não troca a folha escolhida.
  - Um código completo já escolhe a folha; Enter escolhe a primeira encontrada.
- Em Personalizada: tamanho da folha, formato e tamanho da etiqueta (na redonda, o diâmetro),
  colunas, linhas, as quatro bordas e os espaços. Os campos partem da folha escolhida na
  tabela. Só olhar as prontas não perde o que a pessoa mediu; escolher outra folha, sim.
- **Folhas salvas** (2027-01-01, pedido do usuário). Em Personalizada, **Salvar folha** pede um
  nome, e a folha aparece no começo de Folhas prontas, em todos os modelos. Antes, a medida só
  ficava na predefinição, que é de um modelo só.
  - Ficam em `label_sheets.json`, na pasta de dados do programa: o nome e as medidas, nunca algo
    da tabela de dados.
  - **O modelo guarda as medidas, e não o nome.** Ele sai igual em outro computador ou com a
    folha excluída da lista. Ao abrir, a folha salva é reencontrada pelas medidas
    (`saved_like`); se não houver, o modelo abre em Personalizada.
  - Cada uma ocupa duas linhas na tabela, porque o nome não cabe na coluna do código. Não pode
    ter o código de uma folha do programa como nome.
  - Ao excluir, as medidas ficam nos campos de Personalizada: a saída do modelo não muda sozinha,
    e um clique sem querer se desfaz com Salvar folha.
  - Salvar com o nome de uma que já existe pergunta antes de trocar as medidas.
- **Formato da etiqueta** (cantos retos, arredondados ou redonda): aparece na tabela, com um
  desenho ao lado do código, e na prévia, com o contorno. **A arte é impressa sempre no
  retângulo inteiro** em volta da etiqueta, nunca cortada na curva. Decisão do usuário
  (2027-01-01): com um desvio de 1 mm da impressora, a arte cortada na curva deixaria uma
  linha branca. O que cai fora do contorno fica esmaecido na prévia.
  - A arte inteira, com o contorno em linha tracejada, foi testada na prévia e recusada pelo
    usuário ("muito feio"). Não recolocar. A proposta de imprimir 1 mm a mais nos lados também
    ficou de fora: "vamos manter como estava".
  - O círculo encosta no meio dos quatro lados do quadrado. Nesses pontos não há sobra.
  - O contorno sai também na prévia "Impressão" da tela principal, e nunca na geração
    (`paint_label_shapes`). O arredondado é só um desenho, com 2 mm em todas.
  - Uma arte quadrada não leva sozinha a uma folha redonda: a pessoa escolhe.
- A arte se ajusta à etiqueta: mostrar inteira, preencher (corta) ou esticar, com uma borda
  opcional em volta. Ajustar à largura ou à altura dá sempre um dos dois primeiros casos.
- **A arte pode girar.** Em Automática, gira quando fica maior de lado; a pessoa também pode
  decidir. Uma arte com a medida exata da etiqueta sai exata, a 300 DPI.
- **Sem margem de sangria nem marcas de corte.** As etiquetas já vêm cortadas, e quase todas
  encostam na vizinha de cima: a sangria invadiria a outra.
- "Começar na etiqueta número" aproveita uma folha já usada. Não entra na predefinição,
  porque na próxima vez a folha costuma ser nova. O ajuste fino da impressora entra.
- Nos campos da folha personalizada, a conta fecha sempre: mudar a borda do começo ou o
  espaço acerta a borda do fim; mudar a borda do fim acerta o espaço.
- O verso espelha a grade da folha, e a arte girada aponta para o lado contrário.
- Organogramas não têm este modo.

## De onde vêm as medidas

Estão em `core/label_sheets.py`.

- Base: arquivo `pimaco.xcu` da extensão
  [Pimaco Labels and Business Cards](https://extensions.libreoffice.org/en/extensions/show/pimaco-labels-and-business-cards),
  da própria Pimaco (2009, licença BSD na página da extensão). Só os números foram usados.
- Tamanho e quantidade de 11 códigos A4 conferem com o site da Pimaco.
- Comparação com os modelos equivalentes da Avery no
  [gLabels](https://github.com/jimevins/glabels-qt/tree/master/templates). Nos códigos Carta
  de duas colunas (3081 a 6284), o arquivo trazia 106,8 mm de passo, e a borda direita ficava
  0,5 mm menor que a esquerda. Vale 106,4, como na Avery (106,36).
- O arquivo diz que o A4 tem 279 mm de altura. É erro de digitação: as contas fecham em 297.
- **Redondas** (6092, 6093, 6293, 6094 e A4293): o arquivo não diz que são redondas e traz só
  um retângulo que cabe dentro do círculo. Por isso as três primeiras pareciam não fechar.
  Vale o diâmetro, com o passo do arquivo e a grade no centro da folha.
  - Diâmetros: 42,33 mm no 6093 ([Pimaco](https://www.pimaco.com.br/produto/Etiqueta-Inkjet-laser-Carta-6093-Com-10-Folhas-Pimaco/03240)),
    25,4 no 6092 e 42 no A4293 (lojas). O **63,5 do 6094 é dedução**, pela Avery 5294.
  - No 6092, o arquivo traz 28,9 mm entre as linhas. Vale 28,575, como na
    [Avery 6450](https://labelsheet.app/pt/templates/avery-6450/), também com 63 por folha:
    só assim a borda de cima e a de baixo ficam iguais, com 12,7 mm.
- Cantos retos só na folha inteira (6085) e nos cartões de visita (7087 a 7188), como nas
  equivalentes da Avery. As outras estão como arredondadas.
- **Fora da lista:** 6095 (contradiz a Avery) e a linha A5 (o arquivo mistura folha em pé e
  deitada).
- **Conferência em papel:** em 2027-01-02, o usuário mandou considerá-la feita para lançar a
  1.4.4. Não há registro de quais folhas foram impressas. Se alguém relatar um desvio, começar
  pelas redondas, porque a posição delas vem de conta. Ao corrigir uma medida ali, os modelos
  já salvos com o código passam a usar a nova.

"Pimaco" e "Avery" são marcas dos donos; no programa, "Pimaco" aparece só para indicar
compatibilidade.

## Onde está no código

- `core/label_sheets.py`: catálogo, conta da grade e encaixe da arte.
- `core/saved_label_sheets.py`: folhas salvas pela pessoa.
- `features/generator/label_layout.py`: montagem da folha (`LabelSheetAssembler`), usada pela
  prévia e pela geração, e contorno das etiquetas nas prévias.
- `features/generator/label_controls.py`: os campos da tela.
- `features/cli/edit_labels.py`: linha de comando e IA ([CONTROLE_POR_IA.md](CONTROLE_POR_IA.md)).
- `tests/test_label_sheets.py`: posição de cada etiqueta em pixels, verso, links e telas.

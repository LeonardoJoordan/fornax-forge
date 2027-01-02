# Linha de comando do FORNAX Forge

A linha de comando faz, sem abrir janelas, o que o programa faz: criar e
editar modelos, gerar material em lote, descrever um modelo e criar prévias.
Ela também controla o programa aberto (comando `app`) e serve de base ao
servidor MCP (`mcp`). Ela serve para automações e para assistentes de IA. A
tela e a linha de comando usam o mesmo motor de geração
(`features/generator/job.py`), então o resultado é o mesmo. Visão geral,
segurança e MCP: [Controle por IA](CONTROLE_POR_IA.md).

O uso de IA é opcional. Cada organização decide se quer usá-la, de acordo com o
sigilo dos dados que trata.

## Como chamar

Pelo código-fonte:

```bash
.venv/bin/python main.py <comando> [opções]
```

Pelo programa instalado, use o mesmo executável da interface, seguido do
comando. Por exemplo: `FORNAX_Forge.AppImage gerar …`.

Sem comando, ou com um arquivo `.fornax`, o programa abre a interface normalmente.
`--help` ou `-h` mostra a ajuda no terminal, e `<comando> --help`, a de um comando.

Para automações e IAs, coloque `--json` **antes** do comando. A resposta sai em
uma única linha JSON no stdout, e o progresso vai para o stderr (`--silencioso`
o desliga).

| Código de saída | Significado |
|---|---|
| 0 | sucesso |
| 1 | falha durante a geração |
| 2 | problema de entrada: modelo, dados ou configuração |
| 3 | aviso que exige confirmação explícita |
| 4 | senha necessária ou incorreta |

Em caso de erro, o JSON traz `{"ok": false, "erro": {"codigo": …, "mensagem": …}}`.
Os códigos (`too_many_items`, `password_required`, `dynamic_images_unresolved`…)
são estáveis e servem para tomar decisões automaticamente.

## Comandos

### `comandos`

Lista todos os comandos, os parâmetros e os códigos de saída. Uma IA deve
começar por aqui:

```bash
main.py --json comandos
```

### `listar`

Lista os modelos da biblioteca, com nome, arquivo e proteção.

### `inspecionar MODELO`

Descreve o modelo:

- o tamanho em mm e as páginas;
- cada camada, com identificador, tipo, nome, posição e tamanho em mm, texto
  visível e campos `{variáveis}` usados;
- as **colunas de dados** esperadas;
- os campos de imagem variável;
- os blocos do organograma;
- o formato de saída padrão.

`MODELO` pode ser:
- um arquivo `.fornax`;
- uma pasta de modelo antigo;
- o nome de um modelo da biblioteca.

### `previa MODELO --saida arquivo.png`

Renderiza um PNG do modelo. Com `--dados arquivo.csv --linha N`, preenche a
prévia com o registro N. Também aceita estas opções:
- `--piores N`: em vez de uma linha, os N registros mais arriscados lado a lado;
- `--pagina` (1 = frente);
- `--lado-max` (maior lado da imagem, em pixels);
- `--pasta-imagens`.

### `conferir MODELO [--dados arquivo]`

Lista o que sairia errado, com a camada, as linhas e as medidas: textos que não
cabem, sobrepostos ou escondidos, fotos que faltam, campos vazios. `--formato`
confere também os links, `--pasta-imagens` as fotos, e `--ignorar CODIGOS`
aceita problemas de propósito. O código de saída é 0 mesmo com problemas: leia
`aprovado`. Códigos e exemplos:
[Controle por IA](CONTROLE_POR_IA.md#conferir).

### `comparar MODELO --referencia foto --saida arquivo.png`

Põe o modelo sobre a foto de um documento existente e diz quantos mm falta mover
cada camada. Passo a passo:
[Controle por IA](CONTROLE_POR_IA.md#refazer-um-documento-a-partir-de-uma-foto).

### `gerar MODELO --dados arquivo --saida pasta`

Gera o lote. Cada execução cria `FORNAX - Forja nº N` dentro da pasta de saída,
como na interface.

| Opção | Uso |
|---|---|
| `--formato` | `png`, `jpeg`, `pdf` (um por item) ou `pdf-agrupado`. Sem a opção, usa o último formato salvo no modelo. |
| `--padrao` | Nome dos arquivos, por exemplo `"{nome} - {cargo}"`. |
| `--pasta-imagens` | Pasta das fotos, para modelos com imagem variável. |
| `--aceitar-sem-links` | Confirma gerar imagens de um modelo com links (os links só existem em PDF). |
| `--max-itens` | Limite de segurança, padrão 10.000 itens depois das cópias. |
| `--simular` | Valida tudo e informa a quantidade de itens, sem criar arquivos. |

### `pdf-editavel MODELO --dados arquivo --saida item.pdf`

Salva **um** registro em um PDF com textos, formas e imagens separados, para mudar em
programas como o LibreOffice Draw e o Inkscape. É o mesmo de **Arquivo → Salvar item
em PDF editável**. Opções: `--linha N`, `--pasta-imagens` e `--substituir`, para trocar
um arquivo que já existe.

As assinaturas ficam de fora, para não serem copiadas: `assinaturas_de_fora` diz quantas.
Não serve para organogramas, porque o PDF deles em `gerar` já tem textos de verdade. Para
imprimir, use `gerar`.

### Criar e editar modelos

| Comando | Uso |
|---|---|
| `exemplos` | Lista os exemplos prontos (os mesmos de "Novo modelo"), com o tipo de cada um. |
| `criar NOME` | Cria um modelo na biblioteca: em branco (`--tipo`, `--largura-mm`, `--altura-mm`, `--cor-fundo`), de um exemplo (`--exemplo ID`) ou como cópia (`--base MODELO`). Aceita `--ops` e `--saida arquivo.fornax`. |
| `editar MODELO --ops OPERACOES` | Aplica operações de edição em mm (ver [Controle por IA](CONTROLE_POR_IA.md#editar-modelos)). `--simular` não grava; `--previa arquivo.png` devolve a imagem; `--saida` grava em outro arquivo. |
| `operacoes` | Descreve todas as operações e seus parâmetros. |
| `desfazer MODELO` | Volta à versão anterior (cada gravação guarda uma em `.bak`). Repetir refaz. |
| `documento MODELO` | Exporta o JSON interno do modelo (`--saida`, `--imagens PASTA`). |
| `aplicar MODELO --documento JSON` | Grava um JSON interno alterado. |
| `importar ARQUIVO.fornax` | Copia para a biblioteca com identidade nova (`--nome`, `--com-assinaturas`). |
| `excluir MODELO --confirmar` | Exclui um modelo da biblioteca. |
| `fontes` | Lista as famílias de fontes disponíveis (`--filtro`). |
| `etiquetas` | Lista as folhas de etiquetas prontas e as salvas pela pessoa, com as medidas em mm (`--filtro 618`). Também salva (`--salvar`, `--medidas`), renomeia (`--renomear`, `--novo-nome`) e exclui (`--excluir`) as da pessoa. Para usar uma, `editar` com a operação `saida` ([exemplo](CONTROLE_POR_IA.md#folhas-de-etiquetas)). |

`--ops`, `--documento` e `--parametros` aceitam um arquivo JSON, `-` (entrada
padrão) ou o próprio JSON no argumento. A resposta de `criar` e `editar` traz
a descrição completa do modelo resultante, como `inspecionar`.

Cada modelo tem um **tipo**, que não muda depois de criado (como em "Novo
modelo"): `cartoes` (cartões, certificados e diplomas; o padrão), `textos-longos`
(referências elogiosas, declarações; folha A4 em pé quando em branco) e
`organograma`. O texto corrido (`texto_corrido`) só existe em `textos-longos`,
o verso só em `cartoes` e o organograma só em `organograma`; uma operação fora
do tipo é recusada e nada é gravado. Com `--exemplo` ou `--base`, o tipo vem
deles, e um `--tipo` diferente é recusado (`type_locked`). `inspecionar`
informa o tipo em `tipo_de_modelo`. Modelos anteriores aos tipos são
classificados pela estrutura: com organograma, `organograma`; com caixa
adaptativa, `textos-longos`; os demais, `cartoes`.

A caixa com `texto_corrido: true` é sempre o campo `{texto_longo}`: não envie
`texto` (a operação é recusada). O texto do documento vem dos dados, na coluna
`texto_longo`, e a formatação da caixa (`tamanho`, `cor`, `recuo_mm`,
`espaco_paragrafos`…) vale para ele. Ao ligar a opção numa caixa que já existe, o
conteúdo dela fica guardado no modelo e volta com `texto_corrido: false`.

Nos `textos-longos`, a operação `fundo_das_folhas` faz o mesmo que a régua
"Fundo das folhas" da lista de Camadas: `alvo` é a camada mais alta do fundo,
e ela e as de baixo se repetem em todas as folhas, no mesmo lugar;
`"nenhum": true` deixa só o plano de fundo. A caixa do texto corrido nunca
fica no fundo. `ordem` move a camada dentro do fundo ou acima dele, como no
editor; ao remover a camada mais alta do fundo, a régua desce para a de baixo.
`inspecionar` lista essas camadas em `fundo_das_folhas`. Modelos sem a régua
gravada seguem a regra antiga: o plano de fundo e o que cobre a página
inteira abaixo da caixa.

Sem `--saida`, `editar` regrava o próprio arquivo e preserva a identidade do
modelo. Um modelo protegido só é regravado com a senha, no mesmo modo de
proteção.

**Tamanho da fonte em pt de verdade (desde a 1.4.0).** `tamanho` em
`adicionar_texto` e `alterar` e `tamanho_fonte` em `inspecionar` usam o pt
do Word: 12 é 12 pt impresso. Aceita decimais (12.5, 12.16). Até a 1.3.x, as
caixas de texto usavam uma escala três vezes menor (o 12 do Word era 37,5);
modelos dessas versões são convertidos ao abrir, sem mudar o impresso, e o
JSON de `documento` sai no formato atual (`schema_version` 7). Um JSON enviado
a `aplicar` com `schema_version` 6 ou menor é tratado como antigo e convertido.
Na primeira gravação de um modelo antigo, o arquivo como estava fica ao lado,
em `modelo.fornax.antes-1.4.bak` (ver [Modelos .fornax](GUIA_MODELOS_FORNAX.md)).

### `app ACAO`

Envia uma ação ao FORNAX aberto na mesma conta do sistema. Entre as ações estão `estado`, `selecionar_modelo`, `planilha_definir`,
`gerar`, `captura` e outras. Parâmetros em `--parametros '{…}'`. Lista
completa: [Controle por IA](CONTROLE_POR_IA.md#controle-do-programa-aberto).

### `mcp`

Inicia o servidor MCP via stdio, com uma ferramenta para cada comando.
Configuração: [Controle por IA](CONTROLE_POR_IA.md#servidor-mcp).

## Arquivo de dados

`--dados` também aceita o JSON direto no argumento
(`--dados '[{"nome": "Ana"}]'`), sem criar arquivo com dados pessoais.

Aceita **CSV** (vírgula ou ponto e vírgula, UTF-8 ou Windows-1252, como o Excel
exporta), **TSV** e **JSON**. O JSON pode ser uma lista de objetos ou
`{"linhas": [...]}`.

A primeira linha nomeia as colunas, com os mesmos nomes da planilha da
interface. Maiúsculas e minúsculas não importam:

- campos do modelo (`inspecionar` mostra quais são);
- `Cópias`, só nos cartões, que também aceita `copias` ou `quantidade`. O
  máximo é 1.000 por linha; valores maiores são reduzidos a 1.000, com aviso.
  Textos longos e organogramas saem uma vez, como na planilha; neles, a coluna
  é ignorada com aviso;
- `Bloco`, nos organogramas;
- uma coluna por assinatura, com `TRUE` ou `FALSE`. Sem a coluna, a assinatura
  aparece, como na planilha.

Colunas desconhecidas são ignoradas com um aviso. Campos sem coluna ficam vazios,
também com aviso.

O conteúdo do arquivo é sempre tratado como **texto literal**: `<b>` aparece
escrito no cartão e não vira negrito. O arquivo é lido em memória; nada é
copiado para as pastas do aplicativo.

## Modelos protegidos

- **Sem proteção:** abre normalmente.
- **Proteger assinaturas:** sem senha, gera sem as assinaturas protegidas e
  avisa. Com senha, as inclui.
- **Proteger modelo inteiro:** exige senha.

A senha **nunca** é aceita como argumento, porque ficaria no histórico do
terminal e na lista de processos. Use uma destas formas:

```bash
FORNAX_SENHA='…' main.py gerar modelo.fornax --senha-env FORNAX_SENHA …
main.py gerar modelo.fornax --senha-stdin … < arquivo_com_a_senha
```

## Exemplo completo

```bash
main.py --json inspecionar "Cartão de aniversário"
main.py --json previa "Cartão de aniversário" --dados aniversariantes.csv --linha 1 --saida previa.png
main.py --json gerar "Cartão de aniversário" --dados aniversariantes.csv \
    --saida ~/Cartoes --formato pdf --padrao "{nome}" --simular
main.py --json gerar "Cartão de aniversário" --dados aniversariantes.csv \
    --saida ~/Cartoes --formato pdf --padrao "{nome}"
```

## Windows

No executável do Windows, a saída da linha de comando aparece quando ele é
chamado de um terminal (Prompt ou PowerShell). O build usa
`--windows-console-mode=attach`: aberto pelo menu ou por duplo clique, continua
sem janela de console.

Entrada e saída padrão usam sempre **UTF-8**, também no Windows (desde a
1.3.2). Antes, com a saída redirecionada, o Windows usava cp1252 e os acentos
chegavam corrompidos ao MCP, a `--ops -`, a `--senha-stdin` e à resposta
`--json`. A entrada aceita a marca BOM.

Validado no build 1.3.2 (Windows 11, x64), com a entrada e a saída
redirecionadas: `--json` em UTF-8, `criar`, `previa`, `gerar` (PDF com nomes
acentuados) e o servidor MCP. A interface abre sem console. Falta conferir a
saída do `.exe` digitado diretamente num terminal interativo.

## Desenvolvimento

- Edição: `features/cli/editing.py` (operações; posições em `edit_layout.py`,
  tabelas em `edit_tables.py`, organogramas em `edit_board.py`) e
  `features/cli/authoring.py` (comandos); gravação com as regras de proteção em `features/cli/saving.py`.
- Servidor MCP: `features/cli/mcp_server.py`.
- Controle do programa aberto: `features/workspace/live_control.py`.
- Conferência: `features/generator/model_check.py` (regras) e `worst_cases.py`
  (imagem dos piores casos).
- Comparação com foto: `features/generator/reference_compare.py`.
- Testes: `tests/test_cli.py` e `tests/test_ai_*.py`.

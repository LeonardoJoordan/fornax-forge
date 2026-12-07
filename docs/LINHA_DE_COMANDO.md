# Linha de comando do FORNAX Forge

A linha de comando faz, sem abrir janelas, o que a tela principal faz: gerar
material em lote, descrever um modelo e criar uma prévia. Ela serve para
automações e para assistentes de IA. A tela e a linha de comando usam o mesmo
motor de geração (`features/generator/job.py`), então o resultado é o mesmo.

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
- `--pagina` (1 = frente);
- `--lado-max` (maior lado da imagem, em pixels);
- `--pasta-imagens`.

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

## Arquivo de dados

Aceita **CSV** (vírgula ou ponto e vírgula, UTF-8 ou Windows-1252, como o Excel
exporta), **TSV** e **JSON**. O JSON pode ser uma lista de objetos ou
`{"linhas": [...]}`.

A primeira linha nomeia as colunas, com os mesmos nomes da planilha da
interface. Maiúsculas e minúsculas não importam:

- campos do modelo (`inspecionar` mostra quais são);
- `Cópias`, que também aceita `copias` ou `quantidade`. O máximo é 1.000 por
  linha; valores maiores são reduzidos a 1.000, com aviso;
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
sem janela de console. **Esse comportamento ainda precisa ser validado em um
build Windows.**

## Próximos passos planejados

- Comandos de edição do modelo (camadas, textos, estilos), com desfazer.
- Servidor MCP sobre esses mesmos comandos, para IAs que o suportam.
- Controle do programa aberto, para acompanhar as alterações ao vivo.

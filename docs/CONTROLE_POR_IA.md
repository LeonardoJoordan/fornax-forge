# Controle por IA

O FORNAX Forge pode ser operado por assistentes de inteligência artificial,
como o Claude, e por automações. Tudo o que uma pessoa faz no programa tem um
caminho equivalente para a IA:

| Caminho | Precisa da janela aberta? | Para quê |
|---|---|---|
| [Linha de comando](LINHA_DE_COMANDO.md) | Não | Criar e editar modelos, prévias, geração em lote a partir de arquivos |
| Servidor MCP (`fornax-forge mcp`) | Não | Os mesmos comandos, como ferramentas nativas para assistentes compatíveis com MCP |
| Controle do programa aberto | Sim | Acompanhar ao vivo: escolher modelo, preencher a tabela, gerar, capturar a tela |

**O FORNAX não coleta nem envia dados a ninguém, e não armazena os dados da
tabela.** Nenhum dos três caminhos usa a internet: tudo acontece no
próprio computador.

**O uso de IA é opcional.** O assistente é outro programa: para ajudar, ele lê os
dados do projeto, inclusive a tabela, e pode enviá-los ao serviço de IA que o
opera. Isso depende do assistente escolhido, e não do FORNAX. Antes de trabalhar
com dados pessoais, confira as regras desse serviço.

## Segurança

- **A planilha nunca é gravada em disco.** O controle do programa aberto lê e
  preenche a tabela só em memória, como a interface.
- **Senhas nunca são parâmetros.** Na linha de comando e no MCP, a senha de um
  modelo protegido vem de uma variável de ambiente (`--senha-env` / `senha_env`)
  ou da entrada padrão. Assim ela não fica no histórico do terminal nem na
  conversa com a IA.
- **Modelos protegidos continuam protegidos.** Uma edição só é gravada com a
  senha, e o modelo é regravado no mesmo modo de proteção. Sem a senha, nada é
  alterado: as assinaturas protegidas não se perdem.
- **Canal local automático.** Ao abrir a janela principal, o FORNAX aceita
  comandos de programas da mesma conta, sem ativação no menu ou autorização
  individual por aplicativo. O canal fica restrito à conta do usuário (no Linux, um soquete em `$XDG_RUNTIME_DIR`; no
  Windows, um *named pipe* restrito ao usuário).
- **Confirmações explícitas.** Gerar mais de 2.000 itens, exportar imagens de
  um modelo com links e excluir modelos exigem confirmação explícita da IA
  (`confirmar`, `--aceitar-sem-links`, `--confirmar`).
- **Toda gravação é atômica e reversível.** O arquivo novo é verificado antes
  de substituir o anterior, que fica guardado em `.bak`. O comando `desfazer`
  volta a essa versão.

## Servidor MCP

O servidor MCP expõe cada comando da linha de comando como uma ferramenta
(`fornax_listar`, `fornax_inspecionar`, `fornax_criar`, `fornax_editar`,
`fornax_previa`, `fornax_gerar`, `fornax_pdf_editavel`, `fornax_app`...). Os parâmetros são descritos
em JSON Schema, gerado do próprio parser, então CLI e MCP nunca divergem. As
prévias voltam também como imagem, para a IA ver o resultado. `ops`, `dados`
e `parametros` aceitam o JSON direto no pedido, sem criar arquivos.

Configuração no Claude Code (`.mcp.json` do projeto ou `claude mcp add`):

```json
{
  "mcpServers": {
    "fornax": {
      "command": "/caminho/para/FORNAX_Forge.AppImage",
      "args": ["mcp"]
    }
  }
}
```

Outras formas de chamar o mesmo servidor:

| Instalação | Comando |
|---|---|
| Código-fonte | `.venv/bin/python main.py mcp` |
| AppImage | `FORNAX_Forge.AppImage mcp` |
| Flatpak | `flatpak run com.leobelisario.FornaxForge mcp` |
| Windows | `"C:\Program Files\FORNAX Forge\FORNAX_Forge.exe" mcp` (validado na 1.3.2) |

Para um modelo protegido, defina a senha numa variável de ambiente do
servidor (`"env": {"FORNAX_SENHA": "…"}` na configuração) e passe
`"senha_env": "FORNAX_SENHA"` na ferramenta.

## Como trabalhar bem

O caminho que dá os melhores resultados, também descrito para a IA nas
instruções do servidor MCP:

1. `inspecionar` o modelo e ler `operacoes` uma vez.
2. `editar` com posições relativas, `alinhar` e `distribuir`, em vez de calcular
   coordenadas.
3. `conferir --dados` e corrigir, repetindo até `aprovado` ser verdadeiro.
4. Olhar `previa --piores 6`: a conferência mede, mas não julga a aparência.
5. `gerar`.

### Conferir

`conferir MODELO [--dados …]` mede cada registro como ele sairia impresso e
lista os problemas. A ação `conferir` do programa aberto usa a tabela que está na
tela. É uma ferramenta só para a IA: a interface não tem botão para ela.

```json
{"codigo": "texto_nao_cabe", "nivel": "aviso", "camada": "text:1", "nome_camada": "Nome",
 "campo": "nome", "linhas": [2, 9], "largura_mm": 60.0, "altura_necessaria_mm": 14.1,
 "tamanho_atual_pt": 18.0, "tamanho_que_cabe_pt": 13.5,
 "mensagem": "O texto “Nome” não cabe na caixa: passa 6,1 mm da altura (linhas 2 e 9). Com 13,5 pt, cabe."}
```

- **Erro**: vai sair errado. **Aviso**: vale olhar. **Dica**: pode ser de
  propósito. `aprovado` é verdadeiro sem erros nem avisos.
- As linhas contam a partir de 1, como na tabela. As cópias contam uma vez.
- Foto que não foi achada e erro de planilha trazem também `valores`: o que está
  escrito na tabela.
- `--ignorar campo_vazio,foto_vazia` aceita problemas de propósito.
- `criar` e `editar` já respondem com a conferência do modelo sem dados, em
  `conferencia` (`--sem-conferencia` a dispensa).

| Código | O que aponta |
|---|---|
| `texto_nao_cabe`, `texto_cortado`, `palavra_partida` | Texto maior que a caixa, com o tamanho de letra que resolve |
| `sobreposicao`, `texto_riscado` | Letras em cima de outras letras ou de uma linha fina |
| `texto_escondido`, `contraste_baixo` | Texto coberto por outra camada ou de cor quase igual à do fundo |
| `fora_da_folha`, `perto_da_borda` | O que passa da folha ou fica a menos de 3 mm da borda |
| `tabela_nao_cabe` | Células da tabela gráfica com texto demais |
| `campo_vazio`, `linha_vazia`, `linhas_repetidas`, `valor_suspeito` | Dados que faltam, repetidos ou com erro de planilha (`#REF!`) |
| `coluna_ausente`, `coluna_ignorada` | Colunas dos dados que não batem com os campos do modelo |
| `foto_vazia`, `pasta_de_fotos_ausente`, `foto_nao_encontrada`, `foto_ambigua`, `foto_ilegivel` | Fotos que faltam |
| `foto_baixa_resolucao`, `foto_cortada`, `imagem_baixa_resolucao`, `imagem_esticada`, `imagem_ilegivel` | Qualidade das fotos e das imagens do modelo |
| `fonte_ausente` | Fonte que não existe neste computador |
| `links_so_em_pdf` | Links num formato de imagem (com `--formato`) |
| `sem_blocos`, `blocos_sobrepostos` e os da coluna Bloco | Organogramas |

### Piores casos

`previa MODELO --dados … --piores 6 --saida piores.png` monta uma imagem com
os registros mais arriscados lado a lado: os que têm problema, os textos mais
longos e os mais curtos. As camadas com problema saem contornadas em vermelho,
e `casos` diz a linha e o motivo de cada um. No programa aberto, a ação é
`previa` com `"piores": 6`.

### Refazer um documento a partir de uma foto

A pessoa entrega a foto ou a digitalização de um certificado antigo, e a IA
refaz o modelo. A IA lê o texto e o desenho na imagem; o comando `comparar`
cuida das medidas, que ela não acerta a olho.

1. `criar` o modelo em branco no tamanho do papel.
2. `comparar --modo foto`: a foto com uma régua em %, para ler os quatro cantos
   do papel (`--cantos`). Uma digitalização já recortada dispensa os cantos.
3. `comparar --modo referencia`: a foto endireitada, com régua em mm, para ler as
   posições. `cores_da_foto` traz as cores principais.
4. `editar` para criar as camadas, com o mesmo texto do documento. Se o modelo já
   usa `{campos}`, passe os valores da foto em `--dados`.
5. `comparar` (modo `sobrepor`): vermelho é só a foto, azul é só o modelo, escuro
   é onde os dois coincidem. `camadas` diz quantos mm falta mover cada uma, e
   `operacoes_sugeridas` já vem pronta para `editar --ops`.
6. Repetir até `operacoes_sugeridas` vir vazia. Camadas em `sem_correspondencia`
   não foram achadas na foto: confira-as na imagem. `--area-mm` amplia um pedaço.

A comparação endireita a foto pelos cantos, mas não desfaz papel amassado ou
curvo. Nos testes, feitos com fotos simuladas, as posições ficaram a menos de
meio milímetro. Ela não funciona em organogramas nem lê PDF: salve a página
como imagem.

## Editar modelos

`editar` (e `criar --ops`) recebe uma lista de operações em JSON. As medidas
são em **milímetros**, a partir do canto superior esquerdo; o tamanho da fonte
é em pt de verdade, como no editor e no Word (12 = 12 pt impresso; aceita
decimais, como 12.5); opacidade em %. `alvo` aceita o identificador da
camada (`text:3`, `shape:5`) ou o nome mostrado em Camadas. Use `inspecionar`
para ver os dois.

```json
[
  {"op": "adicionar_forma", "forma": "retangulo", "x_mm": 0, "y_mm": 0,
   "largura_mm": 148, "altura_mm": 14, "cor_preenchimento": "#0b5394", "nome": "Faixa"},
  {"op": "adicionar_texto", "texto": "Certificado de {curso}", "x_mm": 10, "y_mm": 30,
   "largura_mm": 128, "tamanho": 28, "negrito": true, "alinhamento": "centro"},
  {"op": "adicionar_forma", "forma": "elipse", "x_mm": 110, "y_mm": 60,
   "largura_mm": 30, "altura_mm": 30, "campo_imagem": "foto"},
  {"op": "alterar", "alvo": "Faixa", "sombra": {"angulo_luz": 90, "distancia_mm": 0.5}},
  {"op": "saida", "formato": "pdf-agrupado", "padrao_nome": "{nome}"}
]
```

| Operação | O que faz |
|---|---|
| `adicionar_texto` | Caixa de texto; `{campo}` vira coluna da tabela. Sem `altura_mm`, a altura se ajusta ao texto. |
| `adicionar_forma` | Retângulo, elipse ou linha; preenchimento, contorno, cantos arredondados e imagem variável (`campo_imagem`). |
| `adicionar_imagem` | Imagem PNG, JPEG ou SVG do disco; mantém a proporção. |
| `adicionar_tabela`, `alterar_tabela` | Tabela a partir de `dados` (linhas de textos, com `{campo}`): cabeçalho, zebra, bordas, larguras, mesclas; inserir e remover linhas e colunas. |
| `posicionar` | Põe a camada em relação a outra (ver abaixo). |
| `alinhar`, `distribuir` | Como no editor: um objeto se alinha à página, vários entre si; `distribuir` iguala os espaços. |
| `montar_organograma` | Todos os blocos a partir da hierarquia em JSON, já ligados e distribuídos. |
| `adicionar_bloco`, `alterar_bloco`, `remover_bloco`, `organizar_blocos`, `quadro` | Ajustes no organograma: superior, posições, tamanho, bordas, conectores e margem. |
| `alterar` | Qualquer propriedade acima, mais `visivel`, `bloqueado`, `rotacao`, `opacidade` e troca de imagem. |
| `remover`, `duplicar`, `ordem` | Camadas: excluir, copiar (com deslocamento) e levar à frente ou para trás. |
| `documento` | Nome, tamanho em mm e cor de fundo. |
| `saida` | Formato padrão, padrão do nome dos arquivos, imposição, ladrilhos e `etiquetas` (ver abaixo). |
| `verso` | Adicionar ou remover a segunda página. |
| `guia` | Guia vertical ou horizontal, em mm. |
| `campos_internos` | Recurso avançado: grava campos internos da camada, sem conversão de unidades. |
| `fundo_das_folhas` | Textos longos: escolhe a camada mais alta do fundo (`alvo`), que se repete em todas as folhas com as de baixo; `"nenhum": true` deixa só o plano de fundo. |

**Posição relativa.** `abaixo_de`, `acima_de`, `a_direita_de`, `a_esquerda_de` e
`centralizar_em` recebem o nome de outra camada ou `"pagina"`, com
`distancia_mm` e `alinhar`. Valem em `posicionar`, `duplicar`, `alterar` e em
todos os `adicionar_*`, no lugar de `x_mm` e `y_mm`. `pelo_texto` mede as letras
em vez da caixa. Camadas agrupadas andam juntas.

```json
[
  {"op": "adicionar_texto", "nome": "Cargo", "texto": "{cargo}", "largura_mm": 128,
   "alinhamento": "centro", "abaixo_de": "Nome", "distancia_mm": 5, "alinhar": "centro"},
  {"op": "adicionar_tabela", "nome": "Notas", "abaixo_de": "Cargo", "distancia_mm": 8, "cabecalho": true,
   "dados": [["Disciplina", "Nota"], ["Português", "{portugues}"]], "larguras_colunas_mm": [90, 38]},
  {"op": "montar_organograma", "titulos": true, "largura_cartao_mm": 35, "estrutura":
   {"nome": "Direção", "pessoas": 1, "subordinados": [{"nome": "Financeiro", "pessoas": 3}]}}
]
```

Nos organogramas, a frente é o cartão de uma pessoa, e `"pagina": "quadro"` leva
textos, formas, imagens e tabelas para o painel com os blocos.

### Folhas de etiquetas

O mesmo que o modo **Etiquetas** de Configurar saída. `etiquetas` (comando) lista os
códigos prontos e as medidas de cada um.

```json
[{"op": "saida", "formato": "pdf-agrupado", "etiquetas":
  {"codigo": "6180", "encaixe": "inteira", "orientacao": "automatica", "borda_arte_mm": 1, "comecar_em": 5}}]
```

- `encaixe`: `inteira`, `preencher` (corta o que passar) ou `esticar`. `orientacao`, a da
  arte na etiqueta: `automatica`, `modelo` ou `girada`. `ajuste_mm`: `[direita, baixo]`.
- Folha fora da lista: `"codigo": "personalizada"` com `folha_largura_mm`,
  `folha_altura_mm`, `etiqueta_largura_mm`, `etiqueta_altura_mm`, `colunas`, `linhas`,
  `borda_esquerda_mm`, `borda_cima_mm`, `espaco_colunas_mm` e `espaco_linhas_mm`.
  `formato`: `arredondada`, `reta` ou `redonda`. Na redonda, `diametro_mm` no lugar da largura
  e da altura. A arte sai no retângulo inteiro em volta da etiqueta, também nas redondas.
- Folhas da pessoa, salvas em Personalizada, valem para todos os modelos: `"codigo": "Etiqueta do
  mercado"` usa a folha pelo nome. O modelo guarda as medidas, e a resposta traz `folha_salva`.
  Para mexer nelas: `etiquetas --salvar NOME --medidas '{…}'` (as mesmas chaves acima;
  `--substituir` troca a que existe), `--renomear NOME --novo-nome NOVO` e `--excluir NOME`.
- Outra operação muda só o que trouxer, por exemplo `{"comecar_em": 9}`. `"etiquetas": null`
  volta à saída normal. A resposta traz o tamanho com que a arte sai e se ela foi girada.

A lista completa de parâmetros sai de `main.py --json operacoes`. Uma chave que
a operação não conhece volta em `chaves_ignoradas`. As
operações valem juntas: se uma falhar, nada é gravado, e o erro indica qual
operação falhou. `--simular` valida e descreve o resultado sem gravar, e
`--previa arquivo.png` devolve a imagem do resultado.

O texto é escrito com o mesmo mecanismo de texto formatado do editor. Um
modelo criado ou alterado pela IA abre no editor como qualquer outro.

Para mudanças que as operações não cobrem, `documento` exporta o JSON interno
do modelo, e `aplicar` grava um JSON alterado. Nesse formato, as medidas estão
em pixels da cena (300 por polegada).

## Controle do programa aberto

Com o FORNAX aberto, use o comando `app` ou a ferramenta MCP `fornax_app`.
O canal encerra quando a janela principal fecha.

| Ação | Parâmetros | Efeito |
|---|---|---|
| `estado` | `mensagens` (quantas linhas do registro) | Modelo ativo, tipo de modelo, colunas, texto não gerado, formato, pastas, progresso, última pasta gerada, editor aberto |
| `modelos`, `selecionar_modelo` | `nome`, `descartar` | Lista e escolhe o modelo |
| `recarregar` | — | Relê a biblioteca, inclusive modelos alterados pela CLI |
| `desbloquear` | senha via `--senha-env`/`--senha-stdin` | Desbloqueia o modelo protegido ativo |
| `planilha_ler` | `limite` | Lê a tabela (em memória) |
| `planilha_definir` | `linhas` (lista de `{coluna: valor}`), `acrescentar` | Preenche a tabela (em memória) |
| `planilha_limpar` | — | Esvazia a tabela |
| `planilha_resumo` | — | Colunas, vazios, tamanhos e tipos |
| `conferir` | `ignorar` | Confere o modelo com a tabela atual |
| `previa` | `linha`, `piores`, `pagina`, `lado_max`, `saida` | Imagem de uma linha, dos piores casos ou do modelo sem dados |
| `formato`, `pasta_saida`, `pasta_imagens` | `formato` / `pasta` | Configura a geração |
| `gerar`, `parar` | `confirmar` | Inicia ou interrompe a geração; acompanhe com `estado` |
| `pdf_editavel` | `saida` (arquivo `.pdf`), `linha`, `substituir` | Salva um item em PDF editável, sem as assinaturas |
| `abrir_editor` | — | Abre o editor do modelo ativo |
| `captura` | `janela` (`principal`/`editor`), `saida` | Imagem da janela, em PNG |

Nos **textos longos**, a tabela tem uma linha só (um documento por vez): o
texto da caixa adaptativa aparece numa área grande abaixo dela, mas é uma coluna,
sempre `texto_longo`, para `planilha_definir` e `planilha_ler`, que aceitam
exatamente uma linha. A coluna `Cópias` só existe nos cartões. Se houver texto digitado e
ainda não gerado, `selecionar_modelo` recusa a troca (`unsaved_text`) até
gerar ou repetir com `"descartar": true`; na interface, a pessoa vê um aviso.

```bash
main.py --json app selecionar_modelo --parametros '{"nome": "Crachá"}'
main.py --json app planilha_definir --parametros '{"linhas": [{"nome": "Ana"}, {"nome": "Bia"}]}'
main.py --json app pasta_saida --parametros '{"pasta": "/home/ana/Crachás"}'
main.py --json app gerar
main.py --json app estado
```

Um fluxo comum: a IA altera o modelo com `editar`, chama `app recarregar` e
`app captura` para mostrar o resultado na tela da pessoa.

### Protocolo

O canal recebe uma linha JSON por pedido (`{"acao": "estado"}`) e responde
uma linha JSON (`{"ok": true, …}` ou `{"ok": false, "erro": {…}}`). `conferir`
e `previa` rodam em fatias curtas, para a janela não parar; as respostas saem
na ordem dos pedidos. O
endereço é `$XDG_RUNTIME_DIR/fornax-forge-fornax-control` no Linux,
`$XDG_RUNTIME_DIR/app/com.leobelisario.FornaxForge/fornax-control` no
Flatpak (visível também fora da caixa de areia) e o *named pipe*
`fornax-forge-fornax-control-<usuário>` no Windows e no macOS. Código:
`features/workspace/live_control.py`.

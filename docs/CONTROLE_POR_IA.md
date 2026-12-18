# Controle por IA

O FORNAX Forge pode ser operado por assistentes de inteligência artificial,
como o Claude, e por automações. Tudo o que uma pessoa faz no programa tem um
caminho equivalente para a IA:

| Caminho | Precisa da janela aberta? | Para quê |
|---|---|---|
| [Linha de comando](LINHA_DE_COMANDO.md) | Não | Criar e editar modelos, prévias, geração em lote a partir de arquivos |
| Servidor MCP (`fornax-forge mcp`) | Não | Os mesmos comandos, como ferramentas nativas para assistentes compatíveis com MCP |
| Controle do programa aberto | Sim | Acompanhar ao vivo: escolher modelo, preencher a tabela, gerar, capturar a tela |

**O uso de IA é opcional.** Cada organização decide se o usa, de acordo com o
sigilo dos dados que trata. Nenhum dos três caminhos usa a internet: tudo
acontece no próprio computador. Quem envia dados a um serviço de IA é o
assistente escolhido pela organização, não o FORNAX.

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
`fornax_previa`, `fornax_gerar`, `fornax_app`...). Os parâmetros são descritos
em JSON Schema, gerado do próprio parser, então CLI e MCP nunca divergem. As
prévias voltam também como imagem, para a IA ver o resultado.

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
| `alterar` | Qualquer propriedade acima, mais `visivel`, `bloqueado`, `rotacao`, `opacidade` e troca de imagem. |
| `remover`, `duplicar`, `ordem` | Camadas: excluir, copiar (com deslocamento) e levar à frente ou para trás. |
| `documento` | Nome, tamanho em mm e cor de fundo. |
| `saida` | Formato padrão, padrão do nome dos arquivos, imposição e ladrilhos. |
| `verso` | Adicionar ou remover a segunda página. |
| `guia` | Guia vertical ou horizontal, em mm. |
| `campos_internos` | Recurso avançado: grava campos internos da camada, sem conversão de unidades. |
| `fundo_das_folhas` | Textos longos: escolhe a camada mais alta do fundo (`alvo`), que se repete em todas as folhas com as de baixo; `"nenhum": true` deixa só o plano de fundo. |

A lista completa de parâmetros sai de `main.py --json operacoes`. As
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
| `formato`, `pasta_saida`, `pasta_imagens` | `formato` / `pasta` | Configura a geração |
| `gerar`, `parar` | `confirmar` | Inicia ou interrompe a geração; acompanhe com `estado` |
| `abrir_editor` | — | Abre o editor do modelo ativo |
| `captura` | `janela` (`principal`/`editor`), `saida` | Imagem da janela, em PNG |

Nos **textos longos**, a tabela tem uma linha só (um documento por vez): os
campos da caixa adaptativa aparecem numa área grande abaixo dela, mas continuam
sendo colunas para `planilha_definir` e `planilha_ler`, que aceitam exatamente
uma linha. A coluna `Cópias` só existe nos cartões. Se houver texto digitado e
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
uma linha JSON (`{"ok": true, …}` ou `{"ok": false, "erro": {…}}`). O
endereço é `$XDG_RUNTIME_DIR/fornax-forge-fornax-control` no Linux,
`$XDG_RUNTIME_DIR/app/com.leobelisario.FornaxForge/fornax-control` no
Flatpak (visível também fora da caixa de areia) e o *named pipe*
`fornax-forge-fornax-control-<usuário>` no Windows e no macOS. Código:
`features/workspace/live_control.py`.

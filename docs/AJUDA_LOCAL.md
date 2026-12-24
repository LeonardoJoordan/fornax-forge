# Central de ajuda local

A tela principal oferece **Ajuda → Central de ajuda…**, imediatamente abaixo
de **Tutorial interativo…**. O atalho é **F1**. A janela permite pesquisar,
filtrar por categoria e selecionar um tópico sem bloquear a tela principal.
Ao reabrir a central, a busca e a seleção são preservadas durante a sessão.
Clique no nome de uma categoria ou na setinha à esquerda para expandir ou
recolher seus tópicos. Essa navegação mantém o artigo aberto no painel de leitura.

## Conteúdo do editor

Os tópicos vêm de [INVENTARIO_AJUDA_EDITOR.md](INVENTARIO_AJUDA_EDITOR.md).
São **437 tópicos em 241 artigos**, todos escritos, nos três idiomas. Controles
complementares podem compartilhar a explicação quando fazem parte do mesmo fluxo.

A pesquisa ignora acentos e maiúsculas e consulta títulos, palavras relacionadas,
categorias e o texto dos artigos disponíveis. Os termos devem ocorrer no mesmo
tópico, ainda que em campos diferentes. Títulos recebem prioridade sobre palavras
relacionadas, categoria e conteúdo. A busca está vazia ao abrir a central e
apresenta as categorias; uma pesquisa expande os grupos com resultados.

A ajuda abre no idioma do programa: português, inglês ou espanhol, desde a 1.4.3.
Se faltar o catálogo de um idioma, o aplicativo usa `pt_BR`.

## Organização dos arquivos

- `assets/help/pt_BR/`, `en_US/` e `es_ES/`: uma pasta por idioma, com os mesmos
  nomes de arquivos.
- `catalog.json`, em cada pasta: categorias e metadados dos tópicos.
- `*.md`: artigos em Markdown.
- `core/help_catalog.py`: leitura, cache e classificação dos resultados.
- `features/help/help_dialog.py`: janela e entrada pelo menu.

O leitor conserva a formatação Markdown e aplica espaçamento entre seções,
parágrafos e itens de listas. Esse padrão vale para todos os artigos e acompanha
os temas claro e escuro sem modificar a formatação dos documentos do editor.

O aplicativo carrega o catálogo e os textos uma vez, quando a ajuda é aberta,
e pesquisa em memória. O inventário em `docs` não é lido durante a execução.
Os arquivos da ajuda são incluídos na seleção de recursos dos pacotes por
`scripts/release_tools.py`, sem nova dependência de execução.

## Manter e acrescentar artigos

Cada tópico usa um identificador estável do inventário, título, categoria,
palavras relacionadas, arquivo opcional e estado. Por exemplo:

```json
{
  "id": "MAS-09",
  "title": "Editar máscara.",
  "category": "editor-12",
  "keywords": ["máscara", "recorte", "enquadramento"],
  "file": "enquadrar-mascara.md",
  "status": "published"
}
```

O português é o original. **Artigo novo ou mudado precisa ser atualizado nos três
idiomas**, com os mesmos identificadores, arquivos, categorias e links. Os nomes de
botões e menus são os que aparecem na tela naquele idioma. `tests/test_help.py`
barra artigo que falte em um deles.

Criar o arquivo Markdown dentro da pasta do catálogo e preencher `file`.
Usar `file: null` enquanto o artigo não estiver escrito. Categorias e
identificadores devem ser únicos. Um arquivo indicado precisa existir; caminhos
que escapam da pasta do catálogo são rejeitados.

O texto pode incluir títulos, listas, negrito, exemplos e links internos como
`[Imagem variável](help:DIN-01)`. Vários tópicos podem apontar para um mesmo
artigo quando a explicação fizer sentido em conjunto. Ao adicionar ou revisar
arquivos, reiniciar o aplicativo para recarregar o catálogo.

O estado `review` reserva entradas para revisão interna e as oculta da central.
Uma entrada sem texto mostra apenas seu título, categoria e o aviso
“Descrição ainda não disponível.”.

A redação e as pendências são acompanhadas em
[PROGRESSO_AJUDA_EDITOR.md](PROGRESSO_AJUDA_EDITOR.md).

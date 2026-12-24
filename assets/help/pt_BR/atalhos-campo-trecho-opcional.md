## O que é

Com uma palavra selecionada, **Ctrl+1** coloca as chaves em volta dela e cria um campo. Com um trecho selecionado, **Ctrl+2** coloca as barras em volta dele e o torna opcional.

## Para que serve

Criar campos e trechos opcionais sem digitar as chaves `{ }` e as barras `| |`.

## Como usar

1. Dê um duplo clique na caixa de texto e selecione a palavra que será o nome do campo.
2. Pressione **Ctrl+1**. A palavra `nome` vira `{nome}`.
3. Para um trecho opcional, selecione o trecho inteiro, com o campo dentro dele.
4. Pressione **Ctrl+2**. O trecho some do resultado quando o campo estiver vazio.

## Exemplo de uso

No texto “nome — cargo”, transforme as duas palavras em campos com Ctrl+1. Depois, selecione “ — {cargo}” e pressione Ctrl+2: quem não tem cargo aparece só com o nome.

## Dica de uso

Inclua na seleção do trecho opcional o espaço, a vírgula ou o traço que só faz sentido com ele.

## Particularidades e limites

- O nome do campo aceita letras, números e sublinhado, sem espaços. Para duas palavras, use `nome_completo`.
- O trecho opcional precisa ter pelo menos um campo.
- Os atalhos valem no texto escrito na folha e nas células de tabela, e a formatação da seleção é mantida.
- No Mac, use ⌘ no lugar de Ctrl.

## Veja também

- [Placeholder de texto](help:VAR-01).
- [Trechos opcionais](help:VAR-06).
- [Campos variáveis nas células da tabela](help:TBL-09).

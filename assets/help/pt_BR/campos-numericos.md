## O que é

Os campos de números do editor, como posição, largura, espessura, opacidade,
entrelinha e sombra, mostram o valor à esquerda e a unidade em cinza à
direita: **mm** para medidas, **%** para opacidade e espaçamento entre letras,
**pt** para o tamanho da fonte e **°** para ângulos. Logo abaixo de cada campo
há uma faixa discreta de setinhas (`‹‹‹‹  ››››`): onde há essa faixa, dá para
clicar e arrastar.

## Para que serve

Eles permitem ajustar um valor com precisão, digitando, ou aos poucos,
acompanhando o resultado no modelo.

## Como usar

- **Arrastar:** clique na faixa de setinhas abaixo do campo e arraste para a
  direita para aumentar ou para a esquerda para diminuir. Durante o arraste o
  cursor some e as setinhas do sentido do movimento acendem; o valor continua
  mudando mesmo que o mouse chegue à borda da tela.
- **Ajuste fino:** segure **Shift** durante o arraste: o valor anda 10 vezes
  mais devagar. Solte o Shift para voltar à velocidade normal, sem saltos.
  No ângulo de rotação, o arraste anda 0,5° por passo e, com Shift, 0,05°.
- **Digitar:** clique no número, digite o valor e confirme com Enter.
  Contas simples, como `10+2,5`, também funcionam nos campos de medida.
- **Teclado:** com o campo selecionado, as setas para cima e para baixo
  mudam o valor em um passo. Com **Shift**, o passo é dez vezes maior.
- **Rodinha do mouse:** sobre o campo, aumenta ou diminui um passo por vez.

## Exemplo de uso

Para afastar a sombra de um título, arraste a faixa do campo **Distância**
para a direita enquanto observa a prévia. Perto do desejado, segure Shift
para acertar o detalhe, ou digite o valor exato.

## Dica de uso

Passe o mouse sobre o ícone de um campo para ver o nome dele, e sobre a
faixa para lembrar que ela pode ser arrastada.

## Particularidades e limites

- Todas as medidas do editor são em milímetros, pensando na impressão.
- Arrastar mostra a prévia enquanto o mouse se move e registra uma única
  etapa no histórico ao soltar, como ao digitar um valor.
- Quando o valor chega ao máximo, as setinhas da direita ficam apagadas; no
  mínimo, as da esquerda. O valor não passa dos limites do campo.
- No Linux com Wayland, o sistema não permite ao programa reposicionar o
  cursor: o arraste funciona normalmente, mas para na borda da tela.

## Veja também

- [Barra superior do editor](help:UI-02).
- [Painel Texto do editor](help:UI-09).
- [Recuo da primeira linha](help:TXT-23).

## O que é

O campo de **ângulo de rotação**, indicado por graus na barra superior,
define a orientação de objetos gráficos compatíveis. Ele permite ajustes
mais precisos que os botões de quarto de volta. Também dá para girar direto
no objeto, arrastando por fora de um dos cantos.

## Para que serve

Serve para inclinar um elemento decorativo, corrigir a orientação de uma
imagem ou definir um ângulo específico para uma composição.

## Como usar

1. Selecione o objeto ou grupo gráfico.
2. Localize o campo de ângulo, junto dos botões de rotação.
3. Informe o ângulo desejado, em graus, e confirme a edição. Também dá para
   arrastar a faixa abaixo do campo: cada passo gira 0,5°; segurando
   **Shift**, 0,05°, para acertar o detalhe.
4. Para girar direto no objeto, leve o mouse para fora de um dos cantos,
   logo depois da alça verde: o cursor vira uma seta curva. Clique e arraste
   em volta do objeto. Ao lado do cursor aparece o ângulo, e o campo acompanha.
   Segurando **Shift**, o giro anda de 15° em 15°. Com o **Magnetismo** ligado,
   ele gruda em 0°, 90°, 180° e 270° quando passa perto. **Esc** desfaz o giro
   em andamento.
5. Confira a orientação e os limites visíveis no canvas.
6. Para voltar à orientação sem giro de um objeto comum, informe **0°**.

## Exemplo de uso

Uma faixa decorativa deve ficar levemente inclinada. Selecione-a e informe
12° para ajustar a composição, sem usar um giro grande de 90°.

## Dica de uso

Para um objeto comum, o valor é o ângulo final, não uma quantidade que será
somada a cada confirmação. Os botões de 90° alteram esse valor em passos.

## Particularidades e limites

- O campo mostra duas casas decimais, de 0° a 359,99°. Ao passar de 359,99°
  no arraste, o valor continua a partir de 0°.
- As setas do teclado giram 1° por vez (10° com Shift).
- Com vários objetos selecionados (em grupo ou não), o campo mostra o ângulo
  do primeiro selecionado. Mudar o valor gira o conjunto inteiro pela mesma
  diferença, em volta do centro da seleção, como uma composição. O mesmo vale
  para o giro pelo canto, feito nos cantos da moldura da seleção.
- Em cima da alça verde do canto continua sendo redimensionar; a área de giro
  começa onde a alça termina e tem o mesmo tamanho na tela em qualquer zoom.
- O plano de fundo, o texto em edição e as linhas não giram pelo canto. As
  linhas giram pelas pontas; com Shift, a ponta anda de 15° em 15°.
- Linhas usam uma convenção de sinal própria para sua direção. Confira o resultado.
- Girar não muda as dimensões locais L/A nem o tamanho físico da página.
- Elementos girados podem ultrapassar a página mesmo quando suas coordenadas
  de origem continuam dentro dela.

## Veja também

- [Giro anti-horário de 90°](help:TRA-09).
- [Giro horário de 90°](help:TRA-10).
- [Referência das coordenadas](help:TRA-03).
- [Área externa à página](help:NAV-09).

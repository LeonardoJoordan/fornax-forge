## Qué es

Los campos de números del editor, como posición, ancho, grosor, opacidad, interlineado y sombra, muestran el valor a la izquierda y la unidad en gris a la derecha: **mm** para medidas, **%** para opacidad y espaciado entre letras, **pt** para el tamaño de la fuente y **°** para ángulos. Justo debajo de cada campo hay una franja discreta de flechitas (`‹‹‹‹  ››››`): donde está esa franja, se puede hacer clic y arrastrar.

## Para qué sirve

Permiten ajustar un valor con precisión, escribiéndolo, o poco a poco, viendo el resultado en la plantilla.

## Cómo usarlo

- **Arrastrar:** haga clic en la franja de flechitas debajo del campo y arrastre a la derecha para aumentar o a la izquierda para disminuir. Durante el arrastre, el cursor desaparece y las flechitas de ese sentido se encienden; el valor sigue cambiando aunque el ratón llegue al borde de la pantalla.
- **Ajuste fino:** mantenga pulsada **Shift** durante el arrastre: el valor avanza 10 veces más despacio. Suelte Shift para volver a la velocidad normal, sin saltos. En el ángulo de rotación, el arrastre avanza 0,5° por paso y, con Shift, 0,05°.
- **Escribir:** haga clic en el número, escriba el valor y confirme con Enter. Las cuentas simples, como `10+2,5`, también funcionan en los campos de medida.
- **Teclado:** con el campo seleccionado, las flechas arriba y abajo cambian el valor en un paso. Con **Shift**, el paso es diez veces mayor.
- **Rueda del ratón:** sobre el campo, aumenta o disminuye un paso cada vez.

## Ejemplo de uso

Para alejar la sombra de un título, arrastre a la derecha la franja del campo **Distancia** mientras observa la vista previa. Cerca del punto deseado, mantenga pulsada Shift para afinar el detalle, o escriba el valor exacto.

## Consejo

Pase el ratón sobre el icono de un campo para ver su nombre, y sobre la franja para recordar que se puede arrastrar.

## Particularidades y límites

- Todas las medidas del editor están en milímetros, pensando en la impresión.
- Arrastrar muestra la vista previa mientras el ratón se mueve y registra un solo paso en el historial al soltar, igual que al escribir un valor.
- Cuando el valor llega al máximo, las flechitas de la derecha se apagan; en el mínimo, las de la izquierda. El valor no pasa de los límites del campo.
- En Linux con Wayland, el sistema no permite que el programa recoloque el cursor: el arrastre funciona normalmente, pero se detiene en el borde de la pantalla.

## Consulte también

- [Barra superior de transformación, guías e historial](help:UI-02).
- [Panel derecho «Texto»](help:UI-09).
- [Sangría de la primera línea del párrafo](help:TXT-23).

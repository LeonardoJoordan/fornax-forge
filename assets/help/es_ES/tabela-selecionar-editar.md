## Qué es

La tabla tiene tres contextos: objeto entero, selección de celdas y edición del texto de una celda. El primer clic en cualquier parte selecciona el objeto, aunque las celdas tengan un relleno transparente.

## Para qué sirve

Dar formato a un intervalo de una vez, escribir contenido o mover la tabla sin confundir estas acciones.

## Cómo usarlo

1. Haga clic en la tabla para seleccionarla. En este contexto, arrastre cualquier parte de su cuerpo para mover el objeto; use los tiradores verdes de las esquinas y los bordes para cambiar su tamaño.
2. Con la tabla seleccionada, haga clic de nuevo en una celda para entrar en la selección interna. Desde ahí, arrastre entre celdas o use **Shift + clic** para ampliar el intervalo.
3. Haga doble clic, o pulse **Enter** o **F2** para editar. Escribir con una celda seleccionada también inicia la edición.
4. Durante la edición, use el cursor normalmente para seleccionar palabras e insertar saltos de línea con **Enter**.
5. Use **Tab** y **Shift + Tab** para recorrer las celdas. Las combinadas se tratan como una sola celda.
6. **Esc** termina la edición; otro **Esc** limpia la selección interna y permite volver a arrastrar el cuerpo. El marco y la capa también permiten seleccionar el objeto entero.

En la selección interna, mantenga pulsada **Ctrl** y haga clic para añadir celdas separadas. Haga clic otra vez con Ctrl en una celda elegida para quitarla de la selección. Con **Ctrl + arrastrar**, añada un área rectangular sin perder las celdas elegidas antes, aunque empiece sobre una de ellas. Una celda combinada entra o sale entera. **Shift + clic** vuelve a formar un intervalo continuo. Fuera de la selección interna, Ctrl + clic sigue seleccionando objetos en el lienzo.

Con la tabla seleccionada, las flechas de arriba seleccionan columnas enteras y las flechas de la izquierda seleccionan filas enteras. La flecha diagonal de la esquina superior izquierda selecciona todas las celdas. Mantenga pulsada **Ctrl** al hacer clic en una flecha para añadir la fila o columna a la selección actual. Las celdas combinadas entran enteras. Estos controles aparecen solo en el editor y acompañan a la tabla; si están fuera del área visible, mueva la vista para llegar a ellos. Con un zoom muy reducido, aumente el zoom para llegar a los selectores de las filas o columnas estrechas. No aparecen en la vista previa ni en los archivos generados.

Las celdas seleccionadas reciben un realce suave y un contorno. Cuando la selección es separada, cada celda elegida se destaca individualmente. Una barra flotante cerca de la tabla ofrece filas, columnas, combinar/separar, alineación y color de relleno. Con celdas seleccionadas, el formato y Supr actúan solo en ellas; sin selección interna, las herramientas actúan en la tabla entera. Los controles del panel lateral siguen disponibles.

Para cambiar la barra de lugar, sujete el tirador de puntos y arrástrelo a uno de los destinos destacados en grafito claro. Hay **ocho posiciones**, dos arriba, dos abajo y dos en cada lateral: una cerca y otra más alejada de la tabla. Arriba/abajo la barra es horizontal; en los laterales es vertical. La posición elegida se mantiene durante la sesión del editor y acompaña a la tabla y al zoom. **Esc** o soltar fuera de los destinos cancela el arrastre y mantiene la posición anterior.

Los destinos quedan alrededor de la tabla, incluso cuando usted arrastra la barra contraída. Los destacados de arriba y de abajo no superan el ancho de la tabla; los laterales no superan su altura. Esta reducción afecta solo a los destacados: al anclarse, la barra mantiene su tamaño normal o sigue contraída, como estaba.

El botón **−** contrae las herramientas y deja solo el botón **+** para expandirlas y el tirador de arrastre. El extremo derecho de la barra horizontal, o el inferior de la barra vertical, permanece en el mismo lugar. Incluso contraída, la barra se puede arrastrar a otro lado. El fondo y el contorno de la barra usan un 75% de opacidad; los botones y el tirador permanecen opacos. El fondo gris de los destinos usa aproximadamente un 35% de opacidad, que aumenta al 50% cuando el ratón está sobre el destino.

Los botones de alineación muestran el icono de la opción actual. Haga clic para abrir una franja con los iconos de izquierda/centro/derecha o arriba/medio/abajo y elija la alineación deseada. Si el intervalo contiene alineaciones diferentes, ninguna opción queda marcada hasta que usted las iguale.

La franja sigue la orientación de la barra: opciones una al lado de otra cuando la barra está arriba/abajo, y una debajo de otra cuando está a la izquierda/derecha. El menú se abre cerca del botón correspondiente.

El selector usa el mismo grosor y las mismas esquinas redondeadas de la barra, con fondo/contorno al 75% de opacidad y botones opacos.

## Ejemplo de uso

Seleccione el encabezado entero para aplicar negrita. Después, entre solo en la celda «Asignatura» para corregir una palabra.

Para destacar notas específicas, seleccione la primera nota y use Ctrl + clic en las demás. Cambie el relleno para destacar solo esas celdas.

## Consejo

Compruebe si hay un cursor de texto o un intervalo destacado antes de usar Supr o pegar contenido: el contexto cambia el resultado.

## Particularidades y límites

- La selección incluye enteras las celdas combinadas que toca.
- Tab en la última celda no añade filas.
- Una tabla bloqueada no permite editar ni mover sus celdas.
- Una tabla nueva empieza en el contexto de objeto. Los tiradores siguen la proporción configurada en la barra superior; el texto no crece junto con las celdas.
- Hacer clic fuera o cambiar de página termina la edición aceptada; no hace falta borrar el texto para salir.

## Consulte también

- [Atajos y deshacer/rehacer por contexto en la tabla](help:TBL-11).
- [Copiar y pegar celdas, intervalos o texto en la tabla](help:TBL-10).
- [Tabla entera: capas, copias, grupos y organigrama](help:TBL-12).
- [Barras flotantes: atajos, ocho posiciones de anclaje y contracción](help:UI-17).

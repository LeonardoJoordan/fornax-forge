## Qué es

Una máscara vincula una imagen común a una forma cerrada. La imagen pasa a aparecer solo dentro del contorno geométrico de la forma, sin destruir su archivo original.

## Para qué sirve

Encuadrar fotos en rectángulos, esquinas redondeadas o elipses.

## Cómo usarlo

1. Importe una imagen y cree la forma que delimitará su recorte.
2. Seleccione la forma y abra el botón de máscara de la barra flotante. Elija **Seleccionar imagen en el lienzo o en Capas** y haga clic en la imagen que se va a recortar.
3. También puede empezar por la imagen: abra **Aplicar máscara → Seleccionar una forma en el lienzo o en Capas** y haga clic en la forma de recorte.
4. Ajuste el encuadre y finalice.

En el panel lateral, **Propiedades → MÁSCARA** sigue ofreciendo la elección por lista: seleccione el destino y confirme con **Insertar imagen** o **Aplicar**, según el objeto seleccionado.

En la barra flotante de la forma, el atajo de máscara ofrece dos opciones:

- **Seleccionar imagen en el lienzo o en Capas**: activa la selección por clic. Haga clic en la imagen en el dibujo o en su línea en **Capas** para iniciar el encuadre. Hacer clic en otro tipo de elemento, fuera de la selección, o pulsar **Esc** cancela sin aplicar la máscara.
- **Imagen variable**: usa la forma para recibir imágenes diferentes por fila de la tabla de datos. Ajuste el **Campo de la tabla** y el **Ajuste** en **Propiedades → IMAGEN VARIABLE**; la carpeta de imágenes se elige en la pantalla principal.

Cuando la forma ya tiene máscara, este atajo pasa a eliminarla y suelta sus imágenes sin borrarlas. En una imagen variable, desactiva el campo variable. Cuando la **imagen** ya está enmascarada, su botón abre **Editar máscara** y **Eliminar máscara**. Al eliminar desde la imagen se libera solo esa imagen; al eliminar desde la forma se liberan todas las imágenes vinculadas a ella. Durante el encuadre, use **Finalizar/Cancelar** en la barra flotante, los controles del panel lateral o **Enter/Esc**.

## Ejemplo de uso

Use una elipse para recortar una foto de perfil circular en la tarjeta.

## Consejo

Dé un nombre a la imagen y a la forma antes de vincularlas cuando haya varios objetos; así es más fácil localizar el destino en Capas o en la lista del panel lateral.

## Particularidades y límites

- La máscara acepta rectángulos y elipses/círculos; las líneas y el fondo del documento no pueden usarse.
- Una forma con imagen variable no puede recibir a la vez la máscara de imágenes fijas.
- Las firmas no son imágenes comunes para este vínculo.
- Una imagen que ya pertenece a una máscara debe desvincularse antes de recibir otra.

## Consulte también

- [Editar máscara](help:MAS-09).
- [Relación entre el recorte de la máscara, el relleno, el contorno y el redondeo](help:MAS-16).
- [Disponibilidad en las formas y relación con las máscaras de imágenes fijas](help:DIN-08).

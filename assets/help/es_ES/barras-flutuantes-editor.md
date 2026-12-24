## Qué es

La barra flotante reúne atajos cerca del objeto seleccionado en el lienzo. Las herramientas cambian según el objeto, mientras que el arrastre, el anclaje, la contracción y el aspecto siguen el mismo patrón.

## Para qué sirve

Ajustar las propiedades más usadas sin ir al panel lateral en cada cambio, manteniendo el acceso a los controles completos de los paneles.

## Cómo usarlo

1. Seleccione un objeto compatible y compruebe los atajos cerca de él:
   - **Texto:** fuente, tamaño, alineaciones horizontal y vertical, color y opacidad de las letras.
   - **Imagen común:** opacidad general y máscara, incluida la edición o eliminación de una máscara existente.
   - **Rectángulo o elipse:** relleno, activar o desactivar el contorno, opacidad general y máscara o imagen variable.
   - **Tabla:** filas, columnas, combinar/separar, alineaciones y relleno de las celdas.
   - **Selección agrupable o grupo:** agrupar o desagrupar, según el estado actual.
   - **Bloques del organigrama:** conectar a un elemento superior.

   Texto, imagen común, rectángulo, elipse, tabla y grupo también tienen **Alinear** al final de la barra. Las opciones aparecen como iconos justo debajo del botón; detenga el ratón sobre cada una para ver su nombre. Un solo objeto o grupo va al borde o al centro de la página; varios objetos se alinean entre sí. No lo confunda con la alineación del texto o de las celdas, que solo cambia la posición del contenido dentro de la caja.
2. Arrastre por el tirador de puntitos, a la derecha en la barra horizontal o abajo en la vertical.
3. Suelte en un destino destacado. Hay **ocho posiciones**: dos arriba, dos abajo y dos a cada lado.
4. Use **−** para contraer y **+** para expandir. Contraída, la barra conserva solo ese botón y el tirador; el extremo derecho o inferior queda anclado.
5. En los selectores de alineación, elija el icono. La barra muestra la opción actual; el menú sigue su orientación horizontal o vertical.

La posición más cercana deja 20 px entre el objeto y la barra. La segunda deja, además de esos 20 px, el grosor de la barra y otros 30 px, para que los dos destinos no se superpongan. Esas distancias son de la interfaz y no son medidas del documento.

Los botones son opacos. El fondo y el contorno de la barra dejan ver parte del diseño, con un 67% de opacidad en Grafito y un 75% en los demás temas. La muestra bajo la paleta indica el color del texto o del relleno. Si las celdas seleccionadas tienen colores diferentes, la muestra desaparece.

Durante el arrastre, los destinos tienen un 35% de opacidad y el destino bajo el ratón, un 50%. El destacado mantiene el grosor de la barra, pero su longitud puede estar limitada por el ancho o la altura del objeto. La barra conserva su tamaño al anclarse.

## Ejemplo de uso

Una barra sobre la tabla tapa el título. Arrástrela a la posición más alejada de la derecha; queda vertical. Contráigala mientras organiza el resto de la página y expándala cuando necesite añadir una columna.

## Consejo

Use la posición más alejada cuando haya texto o imágenes junto al objeto. Pasar el ratón sobre los iconos muestra la función de cada atajo. La barra de texto usa la opacidad de las letras; la de imagen o forma usa la opacidad general del objeto.

## Particularidades y límites

- La barra acompaña la selección y el zoom; la posición elegida vale durante la sesión del editor, no se guarda con el diseño.
- Las líneas, las firmas, el fondo y los conectores no tienen esta barra; sus controles siguen en los paneles.
- Los objetos bloqueados o las selecciones incompatibles pueden no ofrecer atajos.
- **Esc** durante el arrastre, o soltar fuera de los destinos, mantiene la posición anterior.
- Cerca de los límites del área visible, los destinos pueden desplazarse o coincidir. Aleje la vista o el objeto para acceder a más posiciones.
- Durante el encuadre de una máscara, la barra ofrece **Cancelar** y **Finalizar**, con una orientación encima, en lugar de los atajos normales.
- Las barras y los destinos de arrastre son controles del editor; no aparecen en la vista previa ni en los archivos generados.

## Consulte también

- [Controles disponibles según el tipo de selección](help:UI-12).
- [Diferencia entre la opacidad general, del texto, del relleno y del contorno](help:TRA-13).
- [Seleccionar celdas y editar texto en la tabla](help:TBL-02).
- [Usar como máscara / Aplicar máscara](help:MAS-01).
- [Conectar a elemento desde el menú Cuadro o desde el panel de la estructura](help:HIE-08).
- [Alinear con la página o entre objetos](help:TRA-17).

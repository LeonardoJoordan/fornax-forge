## Qué es

La Página 1 define la tarjeta; el organigrama define el cuadro compuesto; las opciones de **Archivo → Configurar salida** definen la hoja o la división en mosaico para la salida.

## Para qué sirve

Separar el tamaño de los elementos del tamaño del material completo y de la forma de impresión.

## Cómo usarlo

1. Dibuje la tarjeta en la Página 1.
2. Defina su ancho en los bloques y organice el cuadro.
3. Compruebe el tamaño sugerido de la composición.
4. En la pantalla principal, abra **Archivo → Configurar salida** y elija **Elementos por hoja** o **Mosaico**. El botón con la marca de verificación indica el modo activo. Para hojas de etiquetas adhesivas, consulte [Imprimir en hojas de etiquetas](help:UI-23).
5. Elija la hoja y el tamaño final. **Elementos por hoja** organiza los elementos completos en la hoja, siempre centrados; **Mosaico** divide el dibujo en partes para el montaje. El modo no cambia automáticamente cuando usted cambia las medidas. En el organigrama, la composición entera es el elemento de salida: este modo no separa las tarjetas interiores en archivos individuales.
6. En **Mosaico**, arrastre el dibujo en el mapa para ajustar su posición. Las hojas no se mueven durante el arrastre; al soltar, el programa vuelve a calcular la distribución.
7. Use **Restaurar tamaño original** para volver a las dimensiones de la plantilla sin tener que recordar las medidas anteriores.

En la pantalla principal, los formatos son **PNG**, **JPEG**, **PDF separado** y **PDF agrupado**. PNG conserva los píxeles sin pérdidas; JPEG usa una calidad del 95% y compone las regiones transparentes sobre blanco. **PDF separado** crea un archivo por elemento; **PDF agrupado** reúne las páginas. Al generar las tarjetas, el PDF conserva el diseño como imagen y puede contener enlaces, pero no convierte el texto del diseño en texto seleccionable. Para eso, consulte [Guardar un elemento en PDF editable](help:UI-24).

**PDF agrupado** reúne las páginas y usa el nombre de la carpeta de la Forja para identificar el archivo. En las tarjetas individuales, los marcadores y las etiquetas usan el nombre que tendría el archivo individual. En hojas con varias tarjetas, indican intervalos como **Tarjetas de 1 a 8** y **Tarjetas de 9 a 16**. El anverso y el reverso se identifican cuando existen. En mosaico, las posiciones **A1, B1, A2…** identifican las partes; PNG, JPEG y PDF separado generan un archivo por parte, mientras que PDF agrupado las reúne.

## Ejemplo de uso

Tarjetas de 45 × 65 mm pueden formar un cuadro mayor que A4, exportado en partes para el montaje.

## Consejo

Empiece por el tamaño de lectura de la tarjeta; después elija la organización y el plan de salida.

## Particularidades y límites

- Cambiar la hoja de impresión no cambia el dibujo de la Página 1.
- Mosaico genera archivos para imprimir fuera del programa; FORNAX no envía la impresión directamente a la impresora.
- **Margen de sangrado** reserva 5 mm en cada lado de la hoja, indicados en rojo con un 30% de opacidad en la vista previa. Esa indicación no aparece en el archivo generado.
- En **Mosaico**, dos hojas vecinas tienen 5 mm de margen cada una en la unión, un total de 10 mm de papel para recortar. El diseño continúa en el área útil de la hoja siguiente, sin superposición adicional de contenido. Una hoja A4 solo con el margen de sangrado ofrece 200 × 287 mm de área útil.
- Las **Marcas de corte** reservan otros 5 mm en cada lado: 3 mm para los trazos y 2 mm de distancia hasta el contenido. Las opciones son independientes; activar ambas reserva 10 mm por lado y reduce el área disponible para los elementos.
- Las medidas finales se definen en milímetros. La exportación es siempre a 300 PPP, para que las medidas salgan exactas. Si la imagen no cabe en la memoria, use Mosaico: las medidas y la resolución no cambian.
- Cambiar el tamaño al generar exige comprobar la escala final de textos y fotos.
- Los marcadores y las etiquetas son información de navegación del PDF; no añaden títulos sobre el diseño. Su presentación depende del lector de PDF.

## Consulte también

- [Ancho del documento (An), en milímetros](help:DOC-01).
- [Ancho de la tarjeta en milímetros](help:BLO-11).
- [Tamaño sugerido del cuadro en milímetros](help:QUA-09).

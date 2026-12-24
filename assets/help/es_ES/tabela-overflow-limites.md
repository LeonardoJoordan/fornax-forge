## Qué es

El **desbordamiento** ocurre cuando el texto no cabe en el área útil fija de una celda. El editor señala esta situación; la generación produce avisos que identifican la tabla y la celda.

## Para qué sirve

Encontrar cortes de contenido antes de distribuir un boletín o una ficha con texto incompleto.

## Cómo usarlo

1. Observe los indicadores de exceso en la tabla y los avisos de la generación.
2. Compruebe el valor real que sustituyó al campo, no solo el nombre del marcador.
3. Amplíe la fila/columna, ajuste la fuente, reduzca el espaciado interno o revise el texto.
4. Genere una muestra y vuelva a comprobar.

## Ejemplo de uso

Una observación de tres párrafos no cabe en una fila de 8 mm. Aumente la altura reservada o reduzca el contenido antes de generar el boletín.

## Consejo

Pruebe registros con los nombres y las observaciones más largos. Una plantilla correcta con «Ana» puede cortar un nombre compuesto largo.

## Particularidades y límites

- El dibujo recorta el exceso para no invadir la celda vecina; no aumenta la fila ni reduce la fuente automáticamente. El recorte visual no acorta el texto guardado.
- Hay como máximo **100 filas**, **100 columnas** y **1.000 posiciones lógicas por tabla**, además de **20 tablas** y **2.000 posiciones por documento**, sumando páginas y organigrama.
- Combinar no reduce la cuenta de posiciones. Repetir tarjetas en el organigrama no crea nuevas tablas en el documento guardado.
- Límites de contenido: **32 KiB de HTML por celda**, **512 KiB por tabla** y **1 MiB en el documento**. El formato también ocupa ese espacio.
- Una operación no válida se rechaza antes de aplicarse. Mientras se escribe, se conserva el último texto aceptado cuando se supera el límite.
- Las celdas aceptan texto y formato; no aceptan imágenes, recursos externos ni tablas dentro de tablas. No hay fórmulas ni paginación propia.

## Consulte también

- [Medidas de la tabla, las filas y las columnas en milímetros](help:TBL-05).
- [Texto, alineación, ajuste y espacio interno de las celdas](help:TBL-06).
- [Ejemplo: boletín escolar con tabla y datos variables](help:TBL-14).

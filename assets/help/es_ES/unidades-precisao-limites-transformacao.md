## Qué es

Los **campos de transformación** usan unidades y precisiones propias. X/Y y An/Al son medidas en milímetros; la rotación usa grados; la opacidad general usa porcentaje.

## Para qué sirve

Sirve para introducir valores en la unidad correcta y entender por qué el editor redondea un número o limita una dimensión.

## Cómo usarlo

1. Compruebe la etiqueta y la unidad del campo en la barra superior.
2. Seleccione un objeto compatible con el ajuste.
3. Escriba el valor deseado sin mezclar unidades en la expresión.
4. Confirme y compruebe el número que quedó en el campo.
5. Revise la composición, sobre todo cuando llegue al límite del control.

## Ejemplo de uso

Para definir 2,5 cm de ancho, indique **25** en An, porque el campo usa mm. Para la mitad de la opacidad, indique **50** en el campo de porcentaje, no 0,5.

## Consejo

El zoom cambia el tamaño que ve en la pantalla, pero no cambia la unidad de los campos. Use las medidas físicas para diseñar el material en el tamaño deseado.

## Particularidades y límites

- X/Y muestran dos decimales y aceptan de -5000 a 20000 mm en estos controles.
- An/Al muestran dos decimales y normalmente aceptan de 1 a 5000 mm. La altura de una línea puede tener un mínimo de 0,01 mm.
- La rotación muestra dos decimales, entre 0 y 359,99 grados.
- La opacidad general usa porcentajes enteros de 0 a 100.
- Los límites del campo no garantizan que cualquier combinación sea aceptada por el formato de la plantilla o por la generación; el documento y los objetos tienen sus propias validaciones.
- Las medidas del documento y de las tarjetas del cuadro usan sus controles específicos.
- Los pasos de X/Y pueden seguir la cuadrícula en el organigrama. El magnetismo puede ajustar la posición efectiva.
- Los campos no disponibles indican una selección incompatible con esa operación.

## Consulte también

- [Diferencia entre el zoom de la vista y el tamaño físico del documento](help:NAV-11).
- [Cálculos en los campos numéricos que aceptan expresiones matemáticas](help:TRA-15).
- [Panel derecho «Documento»](help:UI-07).
- [Referencia de las coordenadas en páginas comunes y en el organigrama](help:TRA-03).

## Qué es

El **anclaje por el centro** hace que los elementos libres del organigrama ajusten sus centros a la cuadrícula. Esto permite alinear objetos de tamaños diferentes con la misma referencia.

## Para qué sirve

Sirve para mantener la simetría entre bloques, títulos, imágenes y formas sin calcular por separado la posición de cada esquina.

## Cómo usarlo

1. En la pestaña Organigrama, seleccione un elemento libre compatible.
2. Observe X/Y, que representan su centro.
3. Arrástrelo o ajuste las coordenadas a la referencia deseada.
4. Seleccione el otro elemento y use la misma X para alinear los centros en una columna.
5. Use la misma Y para alinear los centros en una franja horizontal.

## Ejemplo de uso

Un bloque de 40 mm y una caja de título de 25 mm deben compartir una columna. Dé a los dos la misma X central para obtener la simetría, aunque tengan anchos diferentes.

## Consejo

En la selección múltiple compatible, el ancla es el centro de los límites conjuntos. Mover ese centro no significa colocar todos los integrantes en el mismo punto.

## Particularidades y límites

- Esto vale para los elementos libres de la pestaña Organigrama; las páginas comunes usan el origen del objeto en los campos X/Y.
- Los textos usan la mitad del paso de la cuadrícula; los demás elementos compatibles usan el paso mayor.
- Las esquinas de los objetos pueden quedar entre líneas de la cuadrícula, según su tamaño.
- Una selección mixta se desplaza en la misma dirección y distancia para conservar las separaciones.
- Las imágenes dentro de máscaras se encuadran junto con la forma, no con este anclaje como objetos libres.
- La referencia de los objetos no es necesariamente el cero de las reglas, que acompaña los límites del documento del cuadro.

## Consulte también

- [Referencia de las coordenadas en páginas comunes y en el organigrama](help:TRA-03).
- [Coordenadas de una selección múltiple](help:TRA-04).
- [Paso de 5 mm para bloques y de 2,5 mm para textos en el organigrama](help:GUI-19).
- [Origen, escala y medidas en milímetros en las reglas](help:GUI-03).

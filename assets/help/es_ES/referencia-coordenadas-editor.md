## Qué es

La **referencia de las coordenadas** es el punto usado para interpretar X e Y. En las páginas comunes, esos campos indican el origen del objeto. En el organigrama, los objetos compatibles usan su centro o el centro de la selección.

## Para qué sirve

Sirve para colocar elementos de tamaños diferentes sin confundir su origen con su centro o con el límite externo del diseño.

## Cómo usarlo

1. Compruebe si la pestaña activa es una página común u Organigrama.
2. Seleccione un objeto y observe los campos **X** e **Y** en la barra superior.
3. En una página común, use el origen del objeto como referencia.
4. En el organigrama, use el centro indicado para los objetos compatibles del primer nivel.
5. Después de cambiar una coordenada, compruebe el resultado y el ajuste a la cuadrícula.

## Ejemplo de uso

En el organigrama, un bloque de 40 mm y un texto de 25 mm pueden quedar centrados en la misma columna al recibir la misma X. En una página común, igualar X en objetos sin rotación alinea sus orígenes a la izquierda, no sus centros.

## Consejo

Al girar un objeto, su origen sigue siendo una referencia de posición, pero puede dejar de coincidir a la vista con la esquina del contorno.

## Particularidades y límites

- En la página común, el origen normalmente corresponde a la esquina superior izquierda del objeto sin rotación.
- En el cuadro, la referencia central vale para los elementos compatibles que no están dentro de otro objeto, como bloques, textos, imágenes y formas libres.
- Las imágenes dentro de máscaras tienen una posición relativa a la forma; use el modo de encuadre para ajustarlas.
- La cuadrícula puede ajustar la posición pedida. Compruebe los valores resultantes.
- Las reglas cuentan desde el límite del documento. En el organigrama, ese límite puede acompañar la composición y su margen; no dé por hecho que el cero de la regla coincide siempre con el origen fijo de las coordenadas de los objetos.

## Consulte también

- [Posición X, en milímetros](help:TRA-01).
- [Posición Y, en milímetros](help:TRA-02).
- [Coordenadas de una selección múltiple](help:TRA-04).
- [Anclaje por el centro de los elementos en el organigrama](help:GUI-20).

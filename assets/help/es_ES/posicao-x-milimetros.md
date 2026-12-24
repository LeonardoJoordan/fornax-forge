## Qué es

El campo **X**, en la barra superior, muestra y ajusta la posición horizontal de la selección en milímetros. La referencia depende de si está en una página común o en la pestaña Organigrama.

## Para qué sirve

Sirve para colocar un elemento con precisión en el eje horizontal y repetir una referencia de alineación sin depender solo del arrastre.

## Cómo usarlo

1. Seleccione el objeto que desea colocar.
2. Localice **X**, en la barra superior del editor.
3. Escriba la posición horizontal deseada, en milímetros, y confirme con Enter o al salir del campo.
4. Compruebe la posición en el lienzo y el valor mostrado.
5. Use **Y** si también quiere ajustar la posición vertical.

## Ejemplo de uso

En una página común, una caja sin rotación debe empezar a 15 mm del lado izquierdo. Seleccione solo esa caja e indique X = 15. En el organigrama, X = 100 coloca el centro del elemento compatible en esa referencia horizontal, según el magnetismo del cuadro.

## Consejo

Para alinear centros de elementos con anchos diferentes en el organigrama, use la misma X. En páginas comunes, igualar X alinea los orígenes de los objetos, que normalmente corresponden a la esquina superior izquierda sin rotación.

## Particularidades y límites

- En las páginas comunes, X usa el origen del objeto; no representa necesariamente el lado visible de un objeto girado.
- En el organigrama, los objetos compatibles del primer nivel usan el centro; varios objetos seleccionados usan el centro de los límites conjuntos y se desplazan la misma distancia.
- En páginas comunes, una selección múltiple usa un objeto de referencia. Para colocar toda una composición de forma previsible, compruebe la agrupación o use el arrastre conjunto; el campo no representa su centro total.
- El magnetismo puede influir en la posición; compruebe el resultado después de confirmar.
- Una guía vertical se puede colocar con X. Una guía horizontal usa Y.
- Sin una selección compatible o con el fondo, el campo puede quedar deshabilitado.
- Los valores negativos pueden dejar el objeto fuera de la página; esto no amplía automáticamente el área generada de una página común.

## Consulte también

- [Posición Y, en milímetros](help:TRA-02).
- [Referencia de las coordenadas en páginas comunes y en el organigrama](help:TRA-03).
- [Coordenadas de una selección múltiple](help:TRA-04).
- [Área exterior a la página y contenido con aspecto atenuado](help:NAV-09).

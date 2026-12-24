## Qué es

Las barras verticales delimitan un fragmento opcional con variable: `|texto {campo}|`. Cuando falta uno de los campos de ese fragmento, se elimina; cuando existen todos, el texto aparece sin las barras.

## Para qué sirve

Omitir complementos que no todos los registros tienen y conservar el texto principal.

## Cómo usarlo

1. Escriba la parte principal normalmente.
2. Ponga el complemento y su marcador entre barras, como `| — {funcion}|`.
3. Pruebe una fila con el campo rellenado y otra con el campo vacío.
4. Ajuste los espacios y la puntuación junto al fragmento opcional.

## Ejemplo de uso

Use `{nombre}| — {funcion}|`: un registro sin función muestra solo el nombre, sin una raya suelta.

## Consejo

Incluya dentro de las barras también el separador que solo tiene sentido con el complemento, como una coma, un guion o un salto de línea.

## Particularidades y límites

- Si falta un marcador obligatorio fuera de los fragmentos opcionales, la caja entera se oculta en el resultado rellenado.
- Un fragmento con varias variables solo permanece cuando todas tienen contenido útil.
- Las barras sin marcador no se tratan como fragmento opcional; no se puede poner un fragmento opcional dentro de otro.

## Consulte también

- [Marcador de texto (variable / campo dinámico / `{campo}`)](help:VAR-01).
- [Marcadores visibles en el diseño sin datos rellenados](help:VAR-13).
- [Tarjetas vacías, información válida y ocultación de posiciones sin datos](help:BLO-21).

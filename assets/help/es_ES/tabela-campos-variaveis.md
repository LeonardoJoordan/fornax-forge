## Qué es

Una celda puede contener texto fijo y **marcadores**, como `{nombre}` y `{nota_lengua}`. Los valores vienen de las columnas correspondientes de la tabla de datos de la pantalla principal.

## Para qué sirve

Generar un boletín por estudiante con la misma estructura, sin rellenar cada tabla manualmente en el editor.

## Cómo usarlo

1. Edite la celda y escriba el campo entre llaves, con un nombre simple y sin espacios: `{nota_lengua}`.
2. Dé formato al marcador en la plantilla, por ejemplo, en negrita.
3. Compruebe **Documento → Campos de la tabla**, guarde y rellene los datos en la pantalla principal.
4. Revise la vista previa con registros cortos, largos y vacíos antes de generar.

## Ejemplo de uso

En la fila Lengua, use `{nota_1}`, `{nota_2}` y `{resultado}` en las tres columnas de valores.

## Consejo

Use nombres distintos cuando los valores sean distintos. Repetir `{resultado}` en todas las asignaturas muestra el mismo valor en todas ellas.

## Particularidades y límites

- Los campos vacíos quitan el valor variable, pero no borran la cuadrícula, el relleno ni el texto fijo de la tabla. Cero es un valor válido.
- Sin datos, la vista previa del diseño muestra los marcadores. Se pueden usar fragmentos opcionales entre barras en el texto de la celda.
- El formato del marcador interviene en la sustitución, igual que el formato presente en el dato. Compruebe el resultado de los estilos combinados.
- El cálculo de notas y resultados se debe hacer en la hoja de cálculo de origen; la tabla gráfica no ejecuta fórmulas.
- En la tarjeta de un organigrama, un campo válido solo en la tabla también puede hacer que el registro sirva para rellenar una tarjeta.

## Consulte también

- [Ejemplo: boletín escolar con tabla y datos variables](help:TBL-14).
- [Lista «Campos de la tabla» en el panel Documento](help:VAR-09).
- [Formato aplicado al marcador y al contenido que lo sustituye](help:VAR-05).

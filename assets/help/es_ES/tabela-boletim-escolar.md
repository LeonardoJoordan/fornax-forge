## Qué es

Un ejemplo de composición que usa la tabla gráfica para montar un boletín y la tabla de datos para rellenar un registro por estudiante.

## Para qué sirve

Generar boletines coherentes en lote, con encabezados y celdas editables en la propia plantilla.

## Cómo usarlo

1. Cree la plantilla en el tamaño de papel deseado e inserte una tabla de **6 filas × 4 columnas**.
2. Combine la primera fila entera y escriba **BOLETÍN ESCOLAR**.
3. En la segunda fila, escriba **Asignatura**, **1.er período**, **2.º período** y **Resultado**.
4. En las cuatro filas restantes, escriba las asignaturas en la primera columna y campos propios en las demás, por ejemplo, `{lengua_1}`, `{lengua_2}` y `{lengua_resultado}`.
5. Añada una caja de texto arriba con `{nombre}` y `{grupo}`. Ajuste la tipografía, el fondo de los encabezados y los bordes.
6. Guarde. En la pantalla principal, rellene una fila de datos por estudiante o pegue una hoja de cálculo preparada con esas columnas.
7. Compruebe la vista previa y genere una muestra antes del lote completo.

## Ejemplo de uso

El registro de un estudiante aporta nombre, grupo y notas. Todos los campos de ese registro rellenan un único boletín; cada asignatura tiene sus propias columnas de datos.

## Consejo

Calcule promedios y resultados en la hoja de cálculo de origen y tráigalos listos. La plantilla se centra en la presentación.

## Particularidades y límites

- Las filas gráficas no corresponden a registros de la tabla principal: las seis filas del boletín se rellenan con el mismo registro del estudiante.
- No repita el mismo marcador en asignaturas con valores diferentes.
- Un campo vacío deja la celda sin el valor, pero conserva la cuadrícula y los textos fijos.
- No se ejecuta ninguna fórmula dentro de la tabla. Los colores de aprobado/reprobado no cambian automáticamente según la nota.
- Revise las notas y los textos largos para evitar recortes y confirme el tamaño físico elegido para la salida.

## Consulte también

- [Tabla gráfica: insertarla y distinguirla de la tabla de datos](help:TBL-01).
- [Campos variables y marcadores en las celdas de la tabla](help:TBL-09).
- [Texto que no cabe (desbordamiento) y límites de las tablas](help:TBL-13).

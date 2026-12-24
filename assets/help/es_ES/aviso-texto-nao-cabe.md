## Qué es

Después de pegar o escribir los datos, la tabla **Datos para la plantilla** comprueba si cada texto cabe en la caja reservada en la plantilla. Cuando alguno no cabe, aparece una franja en la parte superior de la tabla. La fila afectada recibe un fondo amarillo suave, y el campo que causa el problema queda en rojo suave.

## Para qué sirve

El aviso muestra, antes de generar, qué registros pueden salir con texto fuera de la caja, cortado o superpuesto a otros elementos.

## Cómo usarlo

1. Pegue los datos en la tabla.
2. Espere un instante: la comprobación ocurre justo después de pegar.
3. Busque las filas destacadas y detenga el ratón sobre el campo en rojo para leer la explicación.
4. Ajuste el dato (por ejemplo, abreviando un segundo nombre) o aumente la caja en el editor de la plantilla.

## Ejemplo de uso

En una lista de 300 certificados, dos nombres muy largos quedan destacados. Usted abrevia «María Fernanda de los Santos Oliveros» como «María Fernanda S. Oliveros» y el aviso desaparece.

## Consejo

En el editor, deje la caja del nombre un poco más grande de lo necesario para los nombres comunes. Así, solo se destacan los casos realmente largos.

## Particularidades y límites

- La comprobación usa la misma medida que la generación: fuente, tamaño, interlineado y espaciado entre letras de la caja.
- Si la propia plantilla ya supera la caja con el nombre del campo, el aviso solo aparece cuando el dato ocupa todavía más espacio.
- El aviso no impide la generación: solo indica dónde comprobar.
- Las cajas del organigrama y las celdas de tablas gráficas no entran en esta comprobación.
- Igual que los datos, el aviso no se guarda: se rehace con cada cambio.

## Consulte también

- [Ajuste automático del texto y espacio disponible en la caja de texto](help:TXT-25).
- [Relación de los campos de la plantilla con las columnas de la tabla de datos](help:VAR-12).
- [Espaciado entre letras](help:TXT-30).

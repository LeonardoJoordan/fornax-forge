## Qué es

Con una palabra seleccionada, **Ctrl+1** pone las llaves alrededor y crea un campo. Con un fragmento seleccionado, **Ctrl+2** pone las barras alrededor y lo hace opcional.

## Para qué sirve

Crear campos y fragmentos opcionales sin escribir las llaves `{ }` ni las barras `| |`.

## Cómo usarlo

1. Haga doble clic en la caja de texto y seleccione la palabra que será el nombre del campo.
2. Pulse **Ctrl+1**. La palabra `nombre` se convierte en `{nombre}`.
3. Para un fragmento opcional, seleccione el fragmento entero, con el campo dentro.
4. Pulse **Ctrl+2**. El fragmento desaparece del resultado cuando el campo está vacío.

## Ejemplo de uso

En el texto «nombre — cargo», transforme las dos palabras en campos con Ctrl+1. Después, seleccione « — {cargo}» y pulse Ctrl+2: quien no tiene cargo aparece solo con el nombre.

## Consejo

Incluya en la selección del fragmento opcional el espacio, la coma o la raya que solo tiene sentido con él.

## Particularidades y límites

- El nombre del campo acepta letras, números y guion bajo, sin espacios. Para dos palabras, use `nombre_completo`.
- El fragmento opcional necesita al menos un campo.
- Los atajos valen en el texto escrito en la hoja y en las celdas de tabla, y se mantiene el formato de la selección.
- En un Mac, use ⌘ en lugar de Ctrl.

## Consulte también

- [Marcador de texto (variable / campo dinámico / `{campo}`)](help:VAR-01).
- [Fragmento opcional delimitado por barras verticales (`|fragmento|`)](help:VAR-06).
- [Campos variables y marcadores en las celdas de la tabla](help:TBL-09).

## Qué es

Los atajos de la tabla distinguen la edición del texto, la selección de la cuadrícula y el objeto entero. Deshacer/rehacer respeta ese contexto.

## Para qué sirve

Editar con rapidez sin borrar la tabla cuando la intención era limpiar una celda.

## Cómo usarlo

| Contexto | Comando | Resultado |
|---|---|---|
| Cuadrícula seleccionada | Enter, F2 o escribir | Inicia la edición de la celda |
| Cuadrícula seleccionada | Flechas / Shift + flechas | Recorre / amplía el intervalo |
| Celdas o texto | Tab / Shift + Tab | Va a la siguiente / anterior |
| Texto en edición | Enter | Inserta un salto de línea |
| Texto en edición | Ctrl+A, Supr, Ctrl+C/V | Actúa en el texto |
| Cuadrícula seleccionada | Ctrl+A | Selecciona todas las celdas |
| Cuadrícula seleccionada | Supr o Retroceso | Limpia el contenido, conserva la estructura |
| Objeto sin selección interna | Supr | Elimina la tabla entera |
| Cuadrícula seleccionada | Ctrl+D | Duplica la tabla entera |
| Celdas o fragmento de texto | Ctrl+B/I/U | Negrita / cursiva / subrayado |
| Edición o cuadrícula | Esc | Termina la edición / limpia la selección interna |

Use **Ctrl+Z** y **Ctrl+Y** para deshacer/rehacer. Mientras hay una edición activa, las operaciones de texto usan primero su historial local; cuando este ya no tiene la acción solicitada, el editor puede volver al historial del documento.

## Ejemplo de uso

Borre los valores de un intervalo con Supr y use Deshacer para recuperarlos, sin eliminar filas.

## Consejo

Para eliminar la tabla entera, seleccione la capa. Así queda claro que la operación es sobre el objeto.

## Particularidades y límites

- Mientras escribe, Ctrl+D permanece en el contexto del editor de texto; use el comando Duplicar de la interfaz para una copia del objeto.
- **Ctrl+S** termina la edición y guarda la plantilla normalmente.
- Deshacer/rehacer en tablas densas puede reconstruir la escena y tardar más. El contenido completo sigue en el historial.
- Los comandos nativos pueden variar según el sistema; los botones de la interfaz siguen disponibles.

## Consulte también

- [Seleccionar celdas y editar texto en la tabla](help:TBL-02).
- [Copiar y pegar celdas, intervalos o texto en la tabla](help:TBL-10).
- [Deshacer (Ctrl+Z)](help:SAL-01).

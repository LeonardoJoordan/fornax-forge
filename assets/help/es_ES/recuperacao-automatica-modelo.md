## Qué es

Una copia de recuperación puede guardar periódicamente los cambios de un archivo `.fornax` abierto para edición. Es independiente del guardado definitivo y se puede ofrecer al volver a abrir el editor.

## Para qué sirve

Reducir pérdidas después de una interrupción inesperada de la sesión.

## Cómo usarlo

1. Guarde la plantilla normalmente durante el trabajo.
2. Si al volver a abrir aparece Recuperar edición, elija si desea recuperar la versión encontrada.
3. Compruebe el contenido recuperado y guárdelo para convertirlo en la versión definitiva.

## Ejemplo de uso

Después de una interrupción, recupere una composición más reciente que la última que guardó.

## Consejo

La recuperación es una segunda oportunidad; Ctrl+S sigue siendo la forma de guardar el trabajo intencionadamente.

## Particularidades y límites

- El intento periódico ocurre cada 60 segundos y puede esperar a que terminen los gestos, las máscaras o los cambios de tamaño.
- Las plantillas que aún no tienen un destino definitivo, o que exigen una nueva copia, no siguen ese mismo guardado automático.
- La recuperación depende de que la copia se haya guardado correctamente y no garantiza incluir la última acción antes de un cierre inesperado.
- Guardar o salir descartando los cambios puede eliminar la recuperación pendiente.

## Consulte también

- [Guardar plantilla (Ctrl+S)](help:SAL-06).
- [Cerrar el editor con cambios sin guardar](help:SAL-13).
- [Autorización y edición de plantillas protegidas](help:SAL-24).

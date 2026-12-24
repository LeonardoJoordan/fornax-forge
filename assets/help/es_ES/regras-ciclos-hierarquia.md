## Qué es

El organigrama valida sus relaciones: un bloque no puede ser superior de sí mismo, tener dos superiores ni formar un ciclo de subordinación.

## Para qué sirve

Conservar un árbol de responsabilidades coherente.

## Cómo usarlo

1. Defina el superior con el árbol, el campo Superior o Conectar a elemento.
2. Si aparece un mensaje de relación no válida, revise el camino de los subordinados.
3. Quite la conexión antigua cuando sea necesario y cree la relación correcta.

## Ejemplo de uso

Si Coordinación ya responde a Dirección, Dirección no puede pasar a responder a Coordinación.

## Consejo

Antes de trasladar una rama, compruebe si el nuevo superior ya está dentro de esa misma rama.

## Particularidades y límites

- El programa impide los ciclos, pero no valida si los cargos son adecuados para la institución.
- Varios bloques pueden quedar sin superior y formar más de una rama principal.
- La posición en el lienzo no crea jerarquía por sí sola.

## Consulte también

- [Arrastrar bloques en el árbol para cambiar el superior](help:HIE-05).
- [Conectar a elemento desde el menú Cuadro o desde el panel de la estructura](help:HIE-08).
- [Cambiar la jerarquía sin recolocar automáticamente los bloques](help:HIE-16).

## Qué es

El programa calcula las rutas según los lados permitidos, los límites de los conjuntos y las demás conexiones. Procura evitar obstáculos y cruces entre relaciones distintas; las conexiones al mismo superior pueden compartir tramos.

## Para qué sirve

Conservar la lectura de la jerarquía al mover los bloques o cambiar su tamaño.

## Cómo usarlo

1. Organice los bloques dejando pasillos entre ellos.
2. Ajuste Entrada y Salida si el camino es más largo de lo necesario.
3. Compruebe los conectores después de cambiar contornos, separaciones o dimensiones.
4. Si aparece un aviso de falta de espacio, separe los bloques o permita otros lados.

## Ejemplo de uso

Deje más distancia entre dos sectores para que sus conexiones lleguen a superiores diferentes sin pasar por el mismo pasillo estrecho.

## Consejo

El espacio libre suele ayudar más que reducir el radio: primero separe los conjuntos, después refine el trazo.

## Particularidades y límites

- La búsqueda procura rutas mejores, pero no garantiza la ausencia total de cruces en cualquier disposición.
- La separación y el contorno externo del conjunto influyen en los límites de los conectores; con contorno solo en las tarjetas, el conjunto sigue siendo su referencia de estructura.
- Cuando no encuentra una ruta libre, el programa mantiene una alternativa y muestra la falta de espacio.
- El trazado no recoloca los bloques automáticamente.

## Consulte también

- [Entrada: permitir por el lado de arriba](help:CON-01).
- [Salida: permitir por el lado de arriba](help:CON-05).
- [Separación del conjunto en milímetros](help:BOR-22).
- [Cambiar la jerarquía sin recolocar automáticamente los bloques](help:HIE-16).

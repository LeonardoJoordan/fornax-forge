## Qué es

Radio de curva define el redondeo de los cambios de dirección del conector, en milímetros. Cero mantiene las esquinas rectas.

## Para qué sirve

Suavizar las conexiones sin cambiar la estructura de subordinación.

## Cómo usarlo

1. Seleccione uno o más conectores.
2. En Propiedades → Conectores, indique el Radio de curva.
3. Use 0 para esquinas rectas o un valor mayor para curvas.
4. Compruebe los tramos cercanos a las tarjetas y ajuste el espacio si es necesario.

## Ejemplo de uso

Use un radio de 3 mm para suavizar los cambios de dirección de un cuadro con tarjetas pequeñas.

## Consejo

Aumentar mucho el valor pide el mayor redondeo posible, pero no garantiza que todas las esquinas usen exactamente ese radio.

## Particularidades y límites

- El radio efectivo está limitado por la longitud de los tramos vecinos y por los obstáculos.
- Una curva puede reducirse o permanecer recta cuando no haya espacio seguro.
- El conector sigue siempre un camino calculado; el recurso no ofrece tiradores para dibujar a mano una curva libre.

## Consulte también

- [Trazado automático y ajuste al mover los bloques](help:CON-24).
- [Aviso de falta de espacio para trazar conexiones](help:CON-28).
- [Espaciado horizontal entre tarjetas](help:BLO-13).

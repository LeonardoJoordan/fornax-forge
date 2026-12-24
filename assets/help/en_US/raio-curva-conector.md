## What it is

Curve radius sets how rounded the changes of direction of the connector are, in millimeters. Zero keeps the corners square.

## What it is for

It softens the connections without changing the reporting structure.

## How to use it

1. Select one or more connectors.
2. In Properties → Connectors, enter the Curve radius.
3. Use 0 for square corners or a higher value for curves.
4. Check the sections close to the cards and adjust the space if necessary.

## Example

Use a radius of 3 mm to soften the changes of direction on a board with small cards.

## Tip

Raising the value a lot asks for the greatest rounding possible, but does not guarantee that every corner uses exactly that radius.

## Details and limits

- The actual radius is limited by the length of the neighboring sections and by the obstacles.
- A curve may be reduced or stay square when there is no safe space.
- The connector still follows a path worked out by the program; there are no handles to draw a free curve by hand.

## See also

- [Automatic routing and adjustment when moving the blocks](help:CON-24).
- [Warning of not enough space to route connections](help:CON-28).
- [Horizontal spacing between cards](help:BLO-13).

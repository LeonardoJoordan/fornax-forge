## What it is

The **coordinate reference** is the point used to interpret X and Y. On regular pages, these fields show the origin of the object. In the organization chart, compatible objects use their center or the center of the selection.

## What it is for

It lets you position elements of different sizes without confusing their origin with their center or with the outer limit of the artwork.

## How to use it

1. Check whether the active tab is a regular page or Organization chart.
2. Select an object and look at the **X** and **Y** fields in the top bar.
3. On a regular page, use the origin of the object as the reference.
4. In the organization chart, use the center shown for compatible top-level objects.
5. After changing a coordinate, check the result and how it fits the grid.

## Example

In the organization chart, a 40 mm block and a 25 mm text can be centered on the same column when they receive the same X. On a regular page, giving the same X to objects without rotation aligns their origins on the left, not their centers.

## Tip

When you rotate an object, its origin is still a position reference, but it may no longer match the corner of the outline you see.

## Details and limits

- On a regular page, the origin normally matches the upper left corner of the object without rotation.
- On the board, the central reference applies to compatible elements that are not inside another object, such as blocks, text, images and free shapes.
- Images inside masks have a position relative to the shape; use the mask editing mode to adjust them.
- The grid may adjust the position you asked for. Check the resulting values.
- The rulers count from the limit of the document. In the organization chart, that limit may follow the composition and its margin; do not assume that the zero of the ruler always matches the fixed origin of the object coordinates.

## See also

- [X position, in millimeters](help:TRA-01).
- [Y position, in millimeters](help:TRA-02).
- [Coordinates of a multiple selection](help:TRA-04).
- [Elements anchored by the center in the organization chart](help:GUI-20).

## What it is

**Anchoring by the center** makes the free elements of the organization chart snap their centers to the grid. This lets you align objects of different sizes by the same reference.

## What it is for

It keeps symmetry between blocks, titles, images and shapes without calculating the position of each corner separately.

## How to use it

1. In the Organization chart tab, select a compatible free element.
2. Look at X/Y, which represent its center.
3. Drag it or adjust the coordinates to the reference you want.
4. Select the other element and use the same X to align the centers in a column.
5. Use the same Y to align the centers in a horizontal strip.

## Example

A 40 mm block and a 25 mm title box need to share a column. Give both the same central X to get symmetry, even with different widths.

## Tip

In a compatible multiple selection, the anchor is the center of the joint limits. Moving this center does not mean placing all the members at the same point.

## Details and limits

- This applies to free elements in the Organization chart tab; regular pages use the origin of the object in the X/Y fields.
- Text uses half the grid step; the other compatible elements use the larger step.
- The corners of the objects may fall between grid lines, depending on their size.
- A mixed selection moves by the same amount and direction to keep the distances.
- Images inside masks are positioned together with the shape, not with this anchoring as free objects.
- The reference of the objects is not necessarily the zero of the rulers, which follows the limits of the board document.

## See also

- [Coordinate reference on regular pages and in the organization chart](help:TRA-03).
- [Coordinates of a multiple selection](help:TRA-04).
- [5 mm step for blocks and 2.5 mm step for text in the organization chart](help:GUI-19).
- [Origin, scale and measurements in millimeters on the rulers](help:GUI-03).

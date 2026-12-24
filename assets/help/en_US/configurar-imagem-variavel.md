## What it is

A variable image links a shape to a table field. Each record tells which photo will be loaded from the folder chosen on the main screen.

## What it is for

It generates cards with different photos using the same area and the same template.

## How to use it

1. Create and select a rectangle or an ellipse.
2. In Properties → Variable image, click Use variable image.
3. Enter a name in Table field, such as Photo.
4. Save and choose the photo folder on the main screen; fill in the matching column.

## Example

A card uses `{name}` for the text and the Photo field for the image of each employee.

## Tip

Use a stable identifier in the file names, such as an employee number, to make them easier to match with the spreadsheet.

## Details and limits

- Lines and the background cannot receive a variable image.
- A shape with a mask of fixed images does not allow this feature at the same time.
- Turning it off removes the link between the field and the shape; it does not turn the external photos into fixed images.

## See also

- [Fit: Fill and crop](help:DIN-03).
- [How the cell value, the file name and the image folder relate](help:DIN-05).
- [Use as mask / Apply mask](help:MAS-01).

## What it is

The variable image cell identifies a file inside the photo folder you set. The editor drawing keeps the reference shape; the real photo depends on the data and the folder.

## What it is for

It links the records to the correct photos, including in the repeated cards of the organization chart.

## How to use it

1. Organize the photos in a folder and select it on the main screen.
2. Fill in the field with the file name, such as `1234.jpg`, or with the name without the extension when there is a single match.
3. In an organization chart, assign the row to the right Block.
4. Check the preview and the warnings about missing images before generating.

## Example

Ana's row contains Photo = `ana.png`; her card in the Administration group receives that photo.

## Tip

Include the extension when there are files with the same name and different formats, to avoid ambiguity.

## Details and limits

- PNG, JPG, JPEG, WEBP and BMP are recognized for variable images.
- Absolute paths and references that leave the folder you set are not accepted.
- An empty field, a missing file, an ambiguous name or an unreadable image does not produce a photo; the shape is still the visual reference.
- External photos are not embedded in the template and need to be available where you generate.

## See also

- [How the block name relates to the Block column of the data table](help:BLO-19).
- [Use a variable image in a shape](help:DIN-01).
- [Placeholders visible in the drawing without data](help:VAR-13).

## What it is

Page 1 defines the card; the organization chart defines the composed board; the options in **File → Configure output** define the sheet or the division into tiles for the output.

## What it is for

It separates the size of the elements from the size of the complete material and from the way it is printed.

## How to use it

1. Draw the card on Page 1.
2. Set its width in the blocks and arrange the board.
3. Check the suggested size of the composition.
4. On the main screen, open **File → Configure output** and choose **Items per sheet** or **Tiles**. The button with the check mark shows the active mode. For adhesive label sheets, see [Printing on label sheets](help:UI-23).
5. Choose the sheet and the final size. **Items per sheet** arranges whole items on the sheet, always centered; **Tiles** divides the drawing into parts for assembly. The mode does not change automatically when you change the measurements. In an organization chart, the whole composition is the output item: this mode does not separate the inner cards into individual files.
6. In **Tiles**, drag the drawing on the map to adjust its position. The sheets stay still while you drag; when you release, the program works out the arrangement again.
7. Use **Restore original size** to go back to the template dimensions without having to remember the previous measurements.

On the main screen, the formats are **PNG**, **JPEG**, **Separate PDFs** and **Combined PDF**. PNG keeps the pixels without loss; JPEG uses 95% quality and places transparent regions over white. **Separate PDFs** creates one file per item; **Combined PDF** gathers the pages. When generating cards, the PDF keeps the artwork as a rendered image and can contain links, but does not turn the text of the artwork into selectable text. For that, see [Saving an item as an editable PDF](help:UI-24).

**Combined PDF** gathers the pages and uses the name of the Forge folder to identify the file. For individual cards, the bookmarks and labels use the name the separate file would have. On sheets with several cards, they show ranges such as **Cards 1 to 8** and **Cards 9 to 16**. Front and back are identified when they exist. In tiles, the positions **A1, B1, A2…** identify the parts; PNG, JPEG and Separate PDFs generate one file per part, while Combined PDF gathers them.

## Example

Cards of 45 × 65 mm can form a board larger than A4, exported in parts for assembly.

## Tip

Start with the reading size of the card; then choose the arrangement and the output plan.

## Details and limits

- Changing the print sheet does not change the drawing on Page 1.
- Tiles generate files to be printed outside the program; FORNAX does not send the print directly to the printer.
- **Bleed margin** reserves 5 mm on each side of the sheet, shown in red with 30% opacity in the preview. This mark does not appear in the generated file.
- In **Tiles**, two neighboring sheets have a 5 mm margin each at the joint, for a total of 10 mm of paper to trim. The artwork continues in the usable area of the next sheet, without an extra overlap of content. An A4 sheet with only the bleed margin offers 200 × 287 mm of usable area.
- **Crop marks** reserve another 5 mm on each side: 3 mm for the lines and 2 mm of distance up to the content. The options are independent; turning on both reserves 10 mm per side, reducing the area available for the items.
- The final measurements are set in millimeters. Exporting is always at 300 DPI, so that the measurements come out exact. If the image does not fit in memory, use Tiles: the measurements and the resolution do not change.
- Resizing when generating means checking the final scale of text and photos.
- Bookmarks and labels are navigation information of the PDF; they do not add titles over the artwork. How they are shown depends on the PDF reader.

## See also

- [Document width (W), in millimeters](help:DOC-01).
- [Card width in millimeters](help:BLO-11).
- [Suggested board size in millimeters](help:QUA-09).

## What it is

Document → Dimensions sets the width W and the height H in millimeters. The format menu offers A1 to A7, Letter, Business card and Square (100 × 100 mm), besides Custom. The three buttons beside it indicate portrait, landscape or square format (1:1). Only one stays active at a time. The proportion link keeps the relation between width and height. On regular pages, the size is shared.

## What it is for

It prepares the physical size of the card, invitation or certificate before you compose the artwork.

## How to use it

1. Open Document and choose a format in the menu above the measurements.
2. Use the orientation buttons to swap width and height. For your own measurements, enter W and H; the menu then shows Custom. Keep the link on to preserve the proportions, or turn it off to change each side freely.
3. Check the objects and the background after the change.
4. In templates with two pages, also check the other page.

## Example

Set 297 × 210 mm for a landscape A4 certificate before arranging the content.

## Tip

The document size, the size of the card on the board and the sheet used to generate are different settings.

## Details and limits

- The regular page accepts from 10 to 10,000 mm (10 meters) in each field of the editor.
- The limit of the drawing area does not depend on the output resolution. A 3 × 3 meter document can be opened, edited and saved even when the whole image cannot be exported at once.
- Exporting is always at **300 DPI**, so that the template measurements come out exact. A 12 cm circle comes out at 12 cm. The program never lowers the resolution to make the image fit in memory.
- Before generating, the program checks the free memory of the computer. Each image at 300 DPI takes about 35 MB for an A4 and about 560 MB for a 1 × 1 m document, and generation may use more than one at a time. Cards and documents up to A4 fit easily even on old computers. In Items per sheet and Tiles, the check is made per sheet. Previews are reduced and do not represent the final quality.
- An image has at most **32,760 pixels per side**, about 2.77 m at 300 DPI. A 3 × 3 m document needs to be split into Tiles to be exported as images.
- Separate and combined PDFs of regular pages still contain images, with no change to vector text. A PDF page accepts up to 5 meters per side; larger documents must be split into tiles. The PDF of the organization chart and of the tiles keeps the existing direct drawing: the memory check applies to images, not to a vector page without a whole bitmap.
- To print at the planned measurements, use actual size/100%. PNG and JPEG record the density in their metadata, which the reader needs to respect; there are small rounding tolerances, especially in JPEG. The PDF records the page size in millimeters, correcting the rounding made by Qt.
- If there is not enough memory, the warning shows how much the image needs and how much is free. Close other programs and try again, or choose **Tiles** in **File → Configure output**: the image is split into sheets and the measurements stay exact. Errors also appear in a warning, even with the log hidden.
- Changing the page does not automatically resize free text and images.
- Swapping the orientation also keeps the positions of the objects; check the composition afterwards.
- Format and orientation are part of Undo and Redo. On square pages, 1:1 is active and the portrait and landscape buttons are disabled. On rectangular pages, 1:1 is disabled and the matching orientation stays active. Clicking the button already active does not turn it off; 1:1 shows the current proportion and does not turn a rectangular page into a square one.
- On the Organization chart page, these controls are disabled: the board dimensions are worked out from its content. Go back to Page 1 to change the card size.
- The linked background follows the page.
- When the proportions of Page 1 change, the height of the organization chart cards is worked out again from their width.

## See also

- [Page 1 as the card template of the organization chart](help:DOC-18).
- [Card width in millimeters](help:BLO-11).
- [Difference between the size of the card, of the board and of the print sheet](help:QUA-11).
- [Inner outline of the background and its link to the page dimensions](help:FOR-30).

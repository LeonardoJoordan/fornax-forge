## What it is

Copying and pasting works according to the context: text being edited, a range of cells or the whole object.

## What it is for

It lets you reuse headers and styles or bring tabular content from Excel and Google Sheets.

## How to use it

1. When you are not editing text, select a range and use **Ctrl+C**.
2. Select the upper left cell of the destination and use **Ctrl+V**.
3. For text inside a single cell, start editing before pasting. Tabs and line breaks will be content of that cell.
4. To copy the whole table, leave the editing and the inner selection with Esc or select its layer; use the object commands.

## Example

Copy a range of four subjects from the external spreadsheet and paste it into a range of the report card already sized for it.

## Tip

Create enough rows and columns before pasting. Pasting a range does not automatically extend the table.

## Details and limits

- Between FORNAX graphic tables, the internal format keeps compatible content, styles and merged cells.
- Tabular text is also made available for external programs. Pasting from outside brings text, without importing colors, formulas or arbitrary HTML.
- A range that does not fit, or that touches an incompatible merged cell, is refused before changing the table; it is not silently cut.
- A partial selection of a merged cell is extended to include the whole cell.
- Copying and pasting cells requires a complete rectangular selection. If the cells chosen with Ctrl + click leave gaps, the program asks for a complete range and preserves the data and the clipboard.

## See also

- [Select cells and edit text in the table](help:TBL-02).
- [Merge and split table cells](help:TBL-04).
- [Whole table: layers, copies, groups and organization chart](help:TBL-12).

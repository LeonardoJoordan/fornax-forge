## What it is

**Overflow** happens when the text does not fit in the fixed usable area of a cell. The editor marks this situation; generation gives warnings that identify the table and the cell.

## What it is for

It finds cut content before you distribute a report card or form with incomplete text.

## How to use it

1. Look at the overflow marks in the table and at the warnings when generating.
2. Check the real value that replaced the field, not just the name of the placeholder.
3. Enlarge the row/column, adjust the font, reduce the inner padding or review the text.
4. Generate a sample and check again.

## Example

A note with three paragraphs does not fit in an 8 mm row. Increase the reserved height or reduce the content before generating the report card.

## Tip

Test records with the longest names and notes. A template that is right with “Ana” may cut a long full name.

## Details and limits

- The drawing cuts what does not fit so that it does not invade the neighboring cell; it does not automatically make the row taller or reduce the font. The saved text is not shortened by the visual cut.
- There are at most **100 rows**, **100 columns** and **1,000 logical positions per table**, besides **20 tables** and **2,000 positions per document**, adding pages and organization chart.
- Merging does not reduce the number of positions. Repeating cards in the organization chart does not create new tables in the saved document.
- Content limits: **32 KiB of HTML per cell**, **512 KiB per table** and **1 MiB in the document**. Formatting also counts toward these limits.
- An invalid operation is refused before it is applied. While typing, the last accepted text is kept when the limit is exceeded.
- Cells accept text and formatting; they do not accept images, external resources or nested tables. There are no formulas or pagination of their own.

## See also

- [Table, row and column dimensions in millimeters](help:TBL-05).
- [Text, alignment, wrapping and inner space of the cells](help:TBL-06).
- [Example: school report card with a table and variable data](help:TBL-14).

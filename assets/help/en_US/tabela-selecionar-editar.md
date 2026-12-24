## What it is

The table has three contexts: the whole object, a selection of cells and editing the text of one cell. The first click anywhere selects the object, even if the cells have a transparent fill.

## What it is for

It lets you format a range at once, write content or move the table without mixing up these actions.

## How to use it

1. Click the table to select it. In this context, drag any part of its body to move the object; use the green handles on the corners and edges to resize it.
2. With the table selected, click a cell again to enter the inner selection. From there, drag across cells or use **Shift + click** to extend the range.
3. Double-click, or press **Enter** or **F2** to edit. Typing with a cell selected also starts editing.
4. While editing, use the cursor as usual to select words and insert line breaks with **Enter**.
5. Use **Tab** and **Shift + Tab** to visit the cells. Merged cells are treated as one cell.
6. **Esc** ends the editing; another **Esc** clears the inner selection, so that you can drag the body again. The frame and the layer also let you select the whole object.

In the inner selection, hold **Ctrl** and click to add separate cells. Click a chosen cell again with Ctrl to remove it from the selection. With **Ctrl + drag**, add a rectangular area without losing the cells chosen before, even if you start over one of them. A merged cell goes in or out as a whole. **Shift + click** forms a continuous range again. Outside the inner selection, Ctrl + click still selects objects on the canvas.

With the table selected, the arrows above select whole columns and the arrows on the left select whole rows. The diagonal arrow in the upper left corner selects all the cells. Hold **Ctrl** while clicking an arrow to add the row or column to the current selection. Merged cells are included as a whole. These controls appear only in the editor and follow the table; if they are outside the visible area, move the view to reach them. At a very low zoom, zoom in to reach the selectors of narrow rows or columns. They do not appear in the preview or in the generated files.

The selected cells receive a soft highlight and an outline. When the selection is separate, each chosen cell is highlighted individually. A floating bar near the table offers rows, columns, merge/split, alignment and fill color. With cells selected, formatting and Delete act only on them; without an inner selection, the tools act on the whole table. The sidebar controls are still available.

To move the bar, hold the dotted handle and drag it to one of the destinations highlighted in light graphite. There are **eight positions**, two above, two below and two on each side: one close to the table and another farther away. Above/below, the bar is horizontal; on the sides, it is vertical. The chosen position lasts for the editor session, following the table and the zoom. **Esc** or releasing outside the destinations cancels the drag and keeps the previous position.

The destinations stay around the table, even when you drag the collapsed bar. The highlights above and below do not go beyond the width of the table; those on the sides do not go beyond its height. This reduction affects only the highlights: when docked, the bar keeps its normal size or stays collapsed, as it was.

The **−** button collapses the tools, leaving only the **+** button to expand them and the dragging handle. The right end of the horizontal bar, or the lower end of the vertical bar, stays in the same place. Even collapsed, the bar can be dragged to another side. The background and outline of the bar use 75% opacity; the buttons and the handle stay opaque. The gray background of the docking destinations uses about 35% opacity, rising to 50% when the mouse is over the destination.

The alignment buttons show the icon of the current option. Click to open a strip with the left/center/right or top/middle/bottom icons and choose the alignment you want. If the range contains different alignments, no option is marked until you make them the same.

The strip follows the orientation of the bar: options side by side when the bar is above/below, and one below the other when it is on the left/right. The menu opens near the matching button.

The selector uses the same thickness and the same rounded corners as the bar, with the background/outline at 75% opacity and opaque buttons.

## Example

Select the whole header to apply bold. Then enter only the “Subject” cell to correct a word.

To highlight specific grades, select the first grade and use Ctrl + click on the others. Change the fill to highlight only those cells.

## Tip

Check whether there is a text cursor or a highlighted range before using Delete or pasting content: the context changes the result.

## Details and limits

- The selection includes the merged cells it touches as a whole.
- Tab in the last cell does not add rows.
- A locked table does not allow editing or moving its cells.
- A new table starts in the object context. The handles follow the proportion setting in the top bar; the text does not grow together with the cells.
- Clicking outside or switching pages finishes the accepted editing; you do not need to delete the text to leave.

## See also

- [Shortcuts and undo/redo by context in the table](help:TBL-11).
- [Copy and paste cells, ranges or text in the table](help:TBL-10).
- [Whole table: layers, copies, groups and organization chart](help:TBL-12).
- [Floating bars: shortcuts, eight docking positions and collapsing](help:UI-17).

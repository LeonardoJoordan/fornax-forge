## What it is

The table shortcuts tell apart editing the text, selecting the grid and the whole object. Undo/redo respects that context.

## What it is for

It lets you edit quickly without deleting the table when you only wanted to clear a cell.

## How to use it

| Context | Command | Result |
|---|---|---|
| Grid selected | Enter, F2 or typing | Starts editing the cell |
| Grid selected | Arrows / Shift + arrows | Moves / extends the range |
| Cells or text | Tab / Shift + Tab | Visits next / previous |
| Text being edited | Enter | Inserts a line break |
| Text being edited | Ctrl+A, Delete, Ctrl+C/V | Acts on the text |
| Grid selected | Ctrl+A | Selects all the cells |
| Grid selected | Delete or Backspace | Clears content, keeps structure |
| Object without inner selection | Delete | Deletes the whole table |
| Grid selected | Ctrl+D | Duplicates the whole table |
| Cells or section of text | Ctrl+B/I/U | Bold / italic / underline |
| Editing or grid | Esc | Ends editing / clears inner selection |

Use **Ctrl+Z** and **Ctrl+Y** to undo/redo. While editing is active, text operations use their local history first; when it no longer has the requested action, the editor may go back to the document history.

## Example

Delete the values of a range with Delete and use Undo to recover them, without removing rows.

## Tip

To delete the whole table, select the layer. This makes it clear that the operation is on the object.

## Details and limits

- While you type, Ctrl+D stays in the context of the text editor; use the Duplicate command of the interface for a copy of the object.
- **Ctrl+S** finishes the editing and saves the template as usual.
- Undoing/redoing in dense tables may rebuild the scene and take longer. The complete content stays in the history.
- Native commands may vary according to the system; the interface buttons are still available.

## See also

- [Select cells and edit text in the table](help:TBL-02).
- [Copy and paste cells, ranges or text in the table](help:TBL-10).
- [Undo (Ctrl+Z)](help:SAL-01).

## What it is

The floating bar has shortcuts close to the object selected on the canvas. The tools change with the object, while dragging, docking, collapsing and appearance follow the same pattern.

## What it is for

Adjust the most used properties without going to the sidebar for every change, while the panels keep the full controls.

## How to use it

1. Select a compatible object and check the shortcuts near it:
   - **Text:** font, size, horizontal and vertical alignment, color and opacity of the letters.
   - **Regular image:** overall opacity and mask, including editing or removing an existing mask.
   - **Rectangle or ellipse:** fill, turning the outline on or off, overall opacity and mask or variable image.
   - **Table:** rows, columns, merge/split, alignment and cell fill.
   - **Groupable selection or group:** group or ungroup, depending on the current state.
   - **Organization chart blocks:** connect to a parent element.

   Text, regular image, rectangle, ellipse, table and group also have **Align** at the end of the bar. The options appear as icons just below the button; rest the mouse on each one to see its name. A single object or group goes to the edge or center of the page; several objects are aligned with each other. Do not confuse this with the alignment of text or cells, which only changes the position of the content inside the box.
2. Drag by the dotted handle, on the right of the horizontal bar or at the bottom of the vertical one.
3. Drop it on a highlighted destination. There are **eight positions**: two above, two below and two on each side.
4. Use **−** to collapse and **+** to expand. When collapsed, the bar keeps only that button and the handle; its right or bottom end stays anchored.
5. In the alignment selectors, choose the icon. The bar shows the current option; the menu follows its horizontal or vertical orientation.

The closest position leaves 20 px between the object and the bar. The second leaves, besides those 20 px, the thickness of the bar and another 30 px, so that the two destinations do not overlap. These distances belong to the interface and are not document measurements.

The buttons are opaque. The background and outline of the bar let part of the artwork show through, with 67% opacity in Graphite and 75% in the other themes. The sample under the palette shows the text or fill color. If the selected cells have different colors, the sample disappears.

While dragging, the destinations have 35% opacity and the one under the mouse, 50%. The highlight keeps the thickness of the bar, but its length may be limited by the width or height of the object. The bar keeps its size when it docks.

## Example

A bar above the table covers the title. Drag it to the farther position on the right; it becomes vertical. Collapse it while you arrange the rest of the page and expand it when you need to add a column.

## Tip

Use the farther position when there is text or images next to the object. Resting the mouse on the icons shows what each shortcut does. The text bar uses the opacity of the letters; the image or shape bar uses the overall opacity of the object.

## Details and limits

- The bar follows the selection and the zoom; the chosen position lasts for the editor session and is not saved with the artwork.
- Lines, signatures, background and connectors do not have this bar; their controls stay in the panels.
- Locked objects or incompatible selections may not offer shortcuts.
- **Esc** while dragging, or dropping outside the destinations, keeps the previous position.
- Near the limits of the visible area, destinations may be shifted or coincide. Move the view or the object away to reach more positions.
- While you position an image inside a mask, the bar offers **Cancel** and **Finish**, with a hint above, instead of the usual shortcuts.
- Bars and drag destinations are editor controls; they do not appear in the preview or in the generated files.

## See also

- [Controls available for each type of selection](help:UI-12).
- [Difference between overall, text, fill and outline opacity](help:TRA-13).
- [Select cells and edit text in the table](help:TBL-02).
- [Use as mask / Apply mask](help:MAS-01).
- [Connect to element from the Board menu or from the structure panel](help:HIE-08).
- [Align to the page or between objects](help:TRA-17).

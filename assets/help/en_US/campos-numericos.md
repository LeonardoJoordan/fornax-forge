## What it is

The number fields of the editor, such as position, width, thickness, opacity, line spacing and shadow, show the value on the left and the unit in gray on the right: **mm** for measurements, **%** for opacity and letter spacing, **pt** for font size and **°** for angles. Just below each field there is a discreet strip of small arrows (`‹‹‹‹  ››››`): where there is a strip, you can click and drag.

## What it is for

They let you adjust a value precisely, by typing, or little by little, watching the result in the template.

## How to use it

- **Drag:** click the strip of arrows below the field and drag right to increase or left to decrease. While dragging, the cursor disappears and the arrows of that direction light up; the value keeps changing even if the mouse reaches the edge of the screen.
- **Fine adjustment:** hold **Shift** while dragging: the value moves 10 times more slowly. Release Shift to return to normal speed, without jumps. For the rotation angle, dragging moves 0.5° per step and, with Shift, 0.05°.
- **Type:** click the number, type the value and confirm with Enter. Simple calculations, such as `10+2.5`, also work in measurement fields.
- **Keyboard:** with the field selected, the up and down arrows change the value by one step. With **Shift**, the step is ten times larger.
- **Mouse wheel:** over the field, it increases or decreases one step at a time.

## Example

To move the shadow of a title away, drag the strip of the **Distance** field to the right while watching the preview. When you are close, hold Shift to get the detail right, or type the exact value.

## Tip

Rest the mouse on the icon of a field to see its name, and on the strip to be reminded that it can be dragged.

## Details and limits

- All the measurements in the editor are in millimeters, with printing in mind.
- Dragging shows the preview while the mouse moves and records a single step in the history when you release, just like typing a value.
- When the value reaches the maximum, the arrows on the right fade; at the minimum, those on the left. The value does not go beyond the limits of the field.
- On Linux with Wayland, the system does not allow the program to reposition the cursor: dragging works normally but stops at the edge of the screen.

## See also

- [Top bar with transform, guide and history controls](help:UI-02).
- [“Text” panel on the right](help:UI-09).
- [First-line indent of the paragraph](help:TXT-23).

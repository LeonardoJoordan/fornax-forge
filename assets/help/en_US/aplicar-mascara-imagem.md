## What it is

A mask links a regular image to a closed shape. The image then appears only inside the geometric outline of the shape, without destroying its original file.

## What it is for

It frames photos in rectangles, rounded corners or ellipses.

## How to use it

1. Import an image and create the shape that will limit its crop.
2. Select the shape and open the mask button in the floating bar. Choose **Select image on canvas or in Layers** and click the image to be cropped.
3. You can also start from the image: open **Apply mask → Select a shape on the canvas or in Layers** and click the cropping shape.
4. Adjust the framing and finish.

In the sidebar, **Properties → MASK** still offers the choice from a list: select the destination and confirm with **Insert image** or **Apply**, depending on the selected object.

In the floating bar of the shape, the mask shortcut offers two options:

- **Select image on canvas or in Layers**: turns on selection by click. Click the image in the drawing or its row in **Layers** to start framing. Clicking another type of item, clicking outside the selection or pressing **Esc** cancels without applying the mask.
- **Variable image**: uses the shape to receive different images for each row of the data table. Adjust the **Table field** and the **Fit** in **Properties → VARIABLE IMAGE**; the image folder is chosen on the main screen.

When the shape already has a mask, this shortcut removes it, releasing its images without deleting them. For a variable image, it turns off the variable field. When the **image** is already masked, its button opens **Edit mask** and **Remove mask**. Removing from the image releases only that image; removing from the shape releases all the images linked to it. While framing, use **Finish/Cancel** in the floating bar, the controls in the sidebar or **Enter/Esc**.

## Example

Use an ellipse to crop a circular profile photo on the card.

## Tip

Name the image and the shape before linking them when there are several objects; it becomes easier to find the destination in Layers or in the sidebar list.

## Details and limits

- A mask accepts rectangles and ellipses/circles; lines and the document background cannot be used.
- A shape with a variable image cannot receive a mask of fixed images at the same time.
- Signatures do not count as regular images for this link.
- An image that already belongs to a mask needs to be released before receiving another one.

## See also

- [Edit mask](help:MAS-09).
- [How the mask crop relates to fill, outline and rounding](help:MAS-16).
- [Availability in shapes and how it relates to masks with fixed images](help:DIN-08).

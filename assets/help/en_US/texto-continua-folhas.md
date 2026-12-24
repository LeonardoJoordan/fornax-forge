## What it is

In **Long texts** templates, one text box can be marked as **Adaptive box (flowing text)**. When the text does not fit on the sheet, it continues on as many sheets as necessary.

## What it is for

It makes statements, references and letters without dividing the text by hand. What is below the box, such as the date and the signature, follows the end of the text.

## How to use it

1. Select the box that will receive the text and check **Adaptive box (flowing text)** in the **Text** panel.
2. In **FLOWING TEXT**, adjust the top margin of the following sheets and the bottom margin of every sheet.
3. Write a field inside the box, such as `{text}`, and save the template.
4. On the main screen, fill in the regular fields in the table row and write or paste the long text in the large area below it.
5. Check the preview and generate the document.

## Example

A statement has the header at the top, the adaptive box with `{text}` and, below it, the date and the signature. With a short text, everything stays on one sheet; with a long text, the signature goes to the last one.

## Tip

Leave between the box and the signature the distance you want to see in the finished document: it is kept after the end of the text.

## Details and limits

- Each template has only one adaptive box.
- The following sheets repeat only the background. The header stays on the first one.
- The last sheet always has at least 2 lines of the text before the signature.
- Pasted text keeps bold, italic and underline. The font, size and color come from the template.
- The text stays in the area after generating; use **Clear** to start another one. Like the other data, it is not saved to disk.

## See also

- [“Sheet background” line in the layer list](help:TXT-32).
- [Template types: cards, long texts and organization charts](help:INI-14).
- [Line spacing](help:TXT-22).
- [Text placeholder (variable / dynamic field / `{field}`)](help:VAR-01).

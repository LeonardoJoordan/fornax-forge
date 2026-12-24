## What it is

With a word selected, **Ctrl+1** puts braces around it and creates a field. With a section of text selected, **Ctrl+2** puts bars around it and makes it optional.

## What it is for

It creates fields and optional sections without typing the braces `{ }` and the bars `| |`.

## How to use it

1. Double-click the text box and select the word that will be the name of the field.
2. Press **Ctrl+1**. The word `name` becomes `{name}`.
3. For an optional section, select the whole section, with the field inside it.
4. Press **Ctrl+2**. The section disappears from the result when the field is empty.

## Example

In the text “name — position”, turn the two words into fields with Ctrl+1. Then select “ — {position}” and press Ctrl+2: a person without a position appears with the name only.

## Tip

Include in the optional section the space, comma or dash that only makes sense with it.

## Details and limits

- The field name accepts letters, numbers and underscores, without spaces. For two words, use `full_name`.
- The optional section needs at least one field.
- The shortcuts work in text written on the sheet and in table cells, and the formatting of the selection is kept.
- On a Mac, use ⌘ instead of Ctrl.

## See also

- [Text placeholder (variable / dynamic field / `{field}`)](help:VAR-01).
- [Optional section between vertical bars (`|section|`)](help:VAR-06).
- [Variable fields and placeholders in table cells](help:TBL-09).

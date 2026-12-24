## What it is

Vertical bars mark an optional section with a variable: `|text {field}|`. When one of the fields in that section is missing, the section is removed; when all of them exist, the text appears without the bars.

## What it is for

It leaves out additions that not every record has, keeping the main text.

## How to use it

1. Type the main part as usual.
2. Put the addition and its placeholder between bars, such as `| — {position}|`.
3. Test a row with the field filled in and another with the field empty.
4. Adjust the spaces and punctuation next to the optional section.

## Example

Use `{name}| — {position}|`: a record without a position shows only the name, without a stray dash.

## Tip

Also put inside the bars the separator that only makes sense with the addition, such as a comma, hyphen or line break.

## Details and limits

- If a required placeholder outside the optional sections is missing, the whole box is hidden in the filled-in result.
- A section with several variables stays only when all of them have useful content.
- Bars without a placeholder are not treated as an optional section; optional sections cannot be placed inside one another.

## See also

- [Text placeholder (variable / dynamic field / `{field}`)](help:VAR-01).
- [Placeholders visible in the drawing without data](help:VAR-13).
- [Empty cards, valid information and hidden positions without data](help:BLO-21).

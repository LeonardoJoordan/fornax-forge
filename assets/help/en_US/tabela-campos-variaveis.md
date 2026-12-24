## What it is

A cell can contain fixed text and **placeholders**, such as `{name}` and `{english_grade}`. The values come from the matching columns of the data table on the main screen.

## What it is for

It generates one report card per student, keeping the same structure, without filling in each table by hand in the editor.

## How to use it

1. Edit the cell and write the field between braces, with a simple name and no spaces: `{english_grade}`.
2. Format the placeholder in the template, for example, in bold.
3. Check **Document → Table fields**, save and fill in the data on the main screen.
4. Review the preview with short, long and empty records before generating.

## Example

In the English row, use `{grade_1}`, `{grade_2}` and `{result}` in the three value columns.

## Tip

Use different names when the values are different. Repeating `{result}` in every subject shows the same value in all of them.

## Details and limits

- Empty fields remove the variable value, but do not delete the grid, the fill or the fixed text of the table. Zero is a valid value.
- Without data, the layout preview shows the placeholders. Optional sections between bars can be used in the cell text.
- The formatting of the placeholder takes part in the replacement, and so does the formatting in the data. Check the result of combined styles.
- Grades and results must be calculated in the source spreadsheet; the graphic table does not run formulas.
- On an organization chart card, a field that is valid only in the table can also make the record suitable to fill a card.

## See also

- [Example: school report card with a table and variable data](help:TBL-14).
- [“Table fields” list in the Document panel](help:VAR-09).
- [Formatting applied to the placeholder and to the content that replaces it](help:VAR-05).

## What it is

An example of a composition that uses the graphic table to build a report card and the data table to fill in one record per student.

## What it is for

It generates consistent report cards in batches, with editable headers and cells in the template itself.

## How to use it

1. Create the template at the paper size you want and insert a table of **6 rows × 4 columns**.
2. Merge the whole first row and write **REPORT CARD**.
3. In the second row, write **Subject**, **Term 1**, **Term 2** and **Result**.
4. In the four remaining rows, write the subjects in the first column and their own fields in the others, for example, `{english_1}`, `{english_2}` and `{english_result}`.
5. Add a text box above with `{name}` and `{class}`. Adjust the typography, the background of the headers and the borders.
6. Save. On the main screen, fill in one data row per student or paste a spreadsheet prepared with those columns.
7. Check the preview and generate a sample before the complete batch.

## Example

The record of a student provides name, class and grades. All the fields of that record fill in a single report card; each subject has its own data columns.

## Tip

Calculate averages and results in the source spreadsheet and bring them ready. The template focuses on the presentation.

## Details and limits

- Graphic rows do not correspond to records in the main table: the six rows of the report card are filled in by the same student record.
- Do not repeat the same placeholder in subjects with different values.
- An empty field leaves the cell without the value, but keeps the grid and the fixed text.
- No formula runs inside the table. Pass/fail colors do not change automatically according to the grade.
- Review long grades and text to avoid cuts, and confirm the physical size chosen for the output.

## See also

- [Graphic table: insert it and tell it from the data table](help:TBL-01).
- [Variable fields and placeholders in table cells](help:TBL-09).
- [Text that does not fit (overflow) and table limits](help:TBL-13).

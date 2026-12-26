# Formulas

A formula calculates a cell's value from numbers and other cells. To use formulas, set a column's type to `formula`, then type an expression starting with `=` into one of its cells:

```
=B1 + B2
```

The cell shows the result. Click it to see and edit the formula itself.

The examples on this page use this table:

|   | A (`item`, str) | B (`price`, float) | C (`qty`, int) | D (`total`, formula) |
|---|-----------------|--------------------|----------------|----------------------|
| 1 | Pen             | 1.5                | 10             | `=B1*C1`             |
| 2 | Book            | 12.0               | 2              | `=B2*C2`             |
| 3 | Bag             | 40.0               |                | `=B3*C3`             |

## Numbers

Write whole numbers (`42`) or decimals with a dot (`2.5`). Don't start a whole number with a zero: `=08` is invalid.

## Arithmetic

| Operator | Meaning            | Example      | Result |
|----------|--------------------|--------------|--------|
| `+`      | Add                | `=C1+C2`     | 12     |
| `-`      | Subtract or negate | `=-C1+4`     | -6     |
| `*`      | Multiply           | `=8*5 + 2`   | 42     |
| `/`      | Divide             | `=C1/4`      | 2.5    |
| `( )`    | Group              | `=2*(3+4)`   | 14     |

`*` and `/` are calculated before `+` and `-`. Otherwise, calculation goes from left to right. Spaces between the parts of an expression are ignored.

## Cell references

Refer to a cell by its column letter and row number, such as `B2`. Lowercase works too.

- Columns go from `A` to `Z`.
- Row 1 is the first row of data. The row with the column names isn't counted.
- You can refer to other formula cells: `=D1+D2` gives 39.
- An empty cell counts as 0, and so does a row past the end of the table.
- In calculations, `true` counts as 1 and `false` as 0.
- Dates count as text, in the form you type them in (`2026-12`, not `December 2026`).
- Text can't be used in a calculation, but a reference on its own copies it: `=A1` gives `Pen`.

References don't change when columns are added or deleted. If you insert a column before `B`, `=B1` points to the new column, so check your formulas afterwards.

Deleting a row does update references: if you delete row 1, `=B2*C2` becomes `=B1*C1`, and ranges that include the row shrink. A reference to the deleted row itself becomes `#REF!`, and the cell shows `#ERROR: Invalid formula` until you fix it.

## Ranges

A range is a block of cells, written as two opposite corners with a colon between them. Ranges only work inside functions.

| Range   | Cells                        |
|---------|------------------------------|
| `C1:C3` | `C1`, `C2`, `C3`             |
| `B2:C2` | `B2`, `C2`                   |
| `B1:C2` | `B1`, `B2`, `C1`, `C2`       |

## Functions

Function names can be written in upper or lower case.

### SUM

`SUM(value, ...)` adds up its arguments. Each one can be a range, a cell, a number or another expression.

| Example                | Result |
|------------------------|--------|
| `=SUM(C1:C3)`          | 12     |
| `=SUM(B2:C2)`          | 14     |
| `=SUM(C1:C3, B1, 10)`  | 23.5   |
| `=SUM(D1:D3) * 2`      | 78     |

Unlike in Excel, text inside the range is an error instead of being skipped.

## Errors

If a formula can't be calculated, its cell shows `#ERROR:` and the reason. The rest of the table isn't affected, except for formulas that use that cell: they show the same error.

| Message                      | Cause                                                                                     | Example       |
|------------------------------|-------------------------------------------------------------------------------------------|---------------|
| `Invalid formula`            | A typo, a missing part, something that isn't supported, or a reference to a deleted row (`#REF!`) | `=1+`         |
| `Unsupported operator`       | An operator other than `+`, `-`, `*` and `/`                                              | `=C1^2`       |
| `Unknown function: AVG`      | The function doesn't exist                                                                | `=AVG(C1:C3)` |
| `Invalid cell: price`        | Not a cell reference; column names can't be used                                          | `=price*2`    |
| `No column Z`                | The table has no such column                                                              | `=Z1`         |
| `Not a number: Pen`          | Text used in a calculation                                                                | `=A1+1`       |
| `Division by zero`           | Dividing by 0 or by an empty cell                                                         | `=B3/C3`      |
| `Circular reference`         | The formula depends on its own result, directly or through other cells                    | `=D1` in `D1` |
| `Number out of range`        | A number is too large                                                                     | `=1e999`      |
| `Too many nested formulas`   | A very long chain of formulas, each using the one below it (about 200 or more)            |               |

### A number in a formula column isn't used as a number

In a formula column, anything that doesn't start with `=` is text. If you type `5`, other formulas that use the cell show `Not a number: 5`. Type `=5` instead.

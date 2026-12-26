---
name: xlr8-tables
description: Read and modify xlr8 tables (spreadsheets) through the xlr8 HTTP API. Use when asked to list, create, read, fill in, bulk edit or change an xlr8 table, or to add, change or delete its rows, columns, cells, enums, dates or formulas on a running xlr8 server.
---

# xlr8 tables

xlr8 is a spreadsheet server. Work with its tables only through the HTTP API: column types live outside the CSV files, so editing the files directly can break a table.

The default base URL is `http://localhost:8000`. There is no authentication. Bodies are JSON (`Content-Type: application/json`). The exact schemas are served at `GET /openapi.json`.

## How a table is structured

- A table has an `id` (UUID), a `name` and a `path` (its CSV file on the server). Every operation takes the `id`; names aren't unique.
- Columns are ordered. Each has a unique name and a type. Column operations take the column's **name**; cells are addressed by **letter** (A-Z), which is the column's position.
- A cell is letter + row, like `B2`. **Row 1 is the first data row**; the column names aren't a row. So `B2` is `rows[1][1]` in a response.
- An empty cell is `null`.

Opening a table, and every successful change to its contents, returns the whole table:

```json
{
  "columns": [
    {"name": "item", "type": "str", "values": null, "colors": null, "date_parts": null},
    {"name": "status", "type": "enum", "values": ["done", "open"], "colors": {"done": "#1fb26b"}, "date_parts": null},
    {"name": "due", "type": "date", "values": null, "colors": null, "date_parts": ["year", "month"]}
  ],
  "rows": [["Pen", "open", "December 2026"], ["Bag", null, null]]
}
```

`rows` holds **displayed** values: formulas are calculated and dates formatted. Get what is actually stored with `/table/cells/raw`, and use that when editing or copying formula and date cells.

## Endpoints

| Request | Body | Notes |
|---|---|---|
| `GET /tables` | | List tables: `id`, `name`, `path`, `version` |
| `POST /tables` | `name`, `path` | Create; `.csv` is added to `path` if missing. If the file exists, its contents are used and types are guessed |
| `GET /tables/{id}` | | Metadata only, no contents |
| `PATCH /tables/{id}` | `name` | Rename |
| `DELETE /tables/{id}` | | Removes the table but keeps its CSV file. Column types, enum values and date parts are lost |
| `POST /table/open` | `table_id` | Read the contents |
| `POST /table/columns/add` | `table_id`, `column`, `name`, `type`, `date_parts`? | Insert an empty column at letter `column`, shifting later ones right. The letter can be at most the first free one |
| `POST /table/columns/update` | `table_id`, `name`, `new_name`?, `type`?, `date_parts`? | Rename and/or convert |
| `POST /table/columns/delete` | `table_id`, `name` | Deletes the column's data, shifting later ones left |
| `POST /table/enums/set` | `table_id`, `name`, `values` | Replaces the **whole** list of allowed values |
| `POST /table/enums/colors` | `table_id`, `name` | Returns `{value: color}` for the values that have a color |
| `POST /table/enums/colors/set` | `table_id`, `name`, `colors` | Adds or changes colors: `{"done": "#1fb26b"}`. Values not listed keep theirs |
| `POST /table/enums/colors/delete` | `table_id`, `name`, `values` | Removes the colors of these values, not the values |
| `POST /table/cells/set` | `table_id`, `cell`, `value` | `null` or `""` clears the cell |
| `POST /table/cells/set-many` | `table_id`, `cells` | `cells` maps cells to values: `{"A1": "Pen", "B1": 1.5}`. All or nothing: one invalid value rejects the whole request |
| `POST /table/rows/delete` | `table_id`, `row` | Deletes row number `row` (1 is the first), moving later ones up |
| `POST /table/cells/raw` | `table_id`, `cell` | Returns `{"value": ...}` as stored |

Note `/tables` (the list) versus `/table` (one table's contents).

## Column types

| Type | Accepted values |
|---|---|
| `str` | Any text |
| `int` | `10` or `"10"`. Not `1.5`, and not `2.0` either |
| `float` | `1.5`, `2` |
| `bool` | `true`, `false`, `1`, `0` |
| `enum` | One of the column's `values`, case-sensitive |
| `date` | Text with exactly the column's `date_parts`, see below |
| `formula` | Text starting with `=`, see below |

Converting a column fails, changing nothing, if any value doesn't fit the new type.

**Enums.** A new enum column allows nothing until `/table/enums/set` is called. To convert an existing column, set its enum values first, then update its type to `enum`. To add one allowed value, send the current `values` plus the new one. A value still used by a cell can't be removed. Colors are optional, always `#rrggbb`; values that stay in the list keep theirs.

**Dates.** `date_parts` is required for a new date column: any combination of `year`, `month`, `date` (day of the month) and `day` (weekday), or `timestamp` alone. Send numbers in year-month-date order, never the displayed form:

| `date_parts` | Send | Displayed |
|---|---|---|
| `year`, `month` | `2026-12` | `December 2026` |
| `month`, `date` | `12-25` | `25 December` |
| `year`, `month`, `date` | `2026-12-25` | `25 December 2026` |
| `year`, `month`, `date`, `day` | `2026-12-25` (weekday is filled in) | `Friday, 25 December 2026` |
| `timestamp` | `2026-12-25 14:30:00` | `2026-12-25 14:30:00` |

Once a column has values its parts can't change, except adding or removing `day` on a full date.

**Formulas.** They support `+ - * /`, parentheses, cell references and `SUM` over ranges: `=B1*C1`, `=SUM(B1:B3, 10) / 2`. There are no other functions, and column names can't be used.
- Each cell has its own formula; set it in every row that needs one.
- Empty cells count as 0. Text in a calculation is an error, also inside `SUM`.
- In a formula column, `5` is text; write `=5`.
- A bad formula is still saved with status 200, and its cell displays `#ERROR: <reason>`. Check the returned `rows`.
- References are **not** adjusted when columns are inserted or deleted. Prefer adding columns at the end; otherwise rewrite the affected formulas.
- Deleting a row **does** adjust references and shrink ranges. A formula that used the deleted row itself gets `#REF!` in its place and displays `#ERROR: Invalid formula`; rewrite it.

## Working safely

1. Find the table's `id` with `GET /tables`, then open it. Work out letters and rows from that response, and again after adding or deleting columns or rows.
2. Send changes to a table **one at a time**, waiting for each response. Each one rewrites the whole file, so parallel changes can overwrite each other. To change several cells, use one `/table/cells/set-many` request.
3. There is no undo. Before deleting a column or row, or overwriting cells the user didn't mention, ask them.

Limits:
- To append a row, set its cells in row `len(rows) + 1`. Setting a cell further down creates all the empty rows in between, so double-check row numbers.
- Rows can't be inserted in the middle or sorted. Tell the user instead of working around it.
- Rows are deleted one per request. To delete several, go from the bottom up so the remaining row numbers stay valid.

## Errors

The reason is in `detail`.

- `400`: the change was rejected, e.g. `B2: Can't convert 1.5 to int`, `No such column: x`, `Column already exists: x`.
- `404`: unknown table `id`, or its CSV file is missing.
- `422`: malformed body, such as a missing field, an unknown type or an invalid UUID. Here `detail` is a list.

## Example

```sh
URL=http://localhost:8000
post() { curl -sS --fail-with-body -H 'Content-Type: application/json' "$URL$1" -d "$2"; }

post /tables '{"name": "Orders", "path": "sales/orders"}'   # returns the id
ID=...

post /table/columns/add "{\"table_id\": \"$ID\", \"column\": \"A\", \"name\": \"price\", \"type\": \"float\"}"
post /table/columns/add "{\"table_id\": \"$ID\", \"column\": \"B\", \"name\": \"qty\", \"type\": \"int\"}"
post /table/columns/add "{\"table_id\": \"$ID\", \"column\": \"C\", \"name\": \"total\", \"type\": \"formula\"}"
post /table/cells/set-many "{\"table_id\": \"$ID\", \"cells\": {\"A1\": 1.5, \"B1\": 10, \"C1\": \"=A1*B1\"}}"   # rows: [[1.5, 10, 15.0]]
```

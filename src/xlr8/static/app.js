const $ = (id) => document.getElementById(id);

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(JSON.stringify(data.detail ?? data));
  return data;
}

function showError(err) {
  $("error").hidden = !err;
  $("error").textContent = err ? err.message : "";
}

const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};

// --- Theme: dark unless light was picked; index.html applies the saved one before the first paint.

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const label = `Switch to ${theme === "light" ? "dark" : "light"} mode`;
  $("theme").title = $("theme").ariaLabel = label;
}

$("theme").onclick = () => {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  setTheme(theme);
  try { localStorage.setItem("theme", theme); } catch { /* storage blocked: lasts until reload */ }
};

// --- Menus: native popovers (they close on Escape and outside clicks), placed next to the button that opens them.

function openMenu(button, menu) {
  menu.showPopover();
  const at = button.getBoundingClientRect();
  const left = Math.min(at.left, innerWidth - menu.offsetWidth - 8);
  const below = at.bottom + 4;
  const top = below + menu.offsetHeight <= innerHeight - 8 ? below : at.top - 4 - menu.offsetHeight;
  menu.style.left = `${Math.max(8, left)}px`;
  menu.style.top = `${Math.max(8, top)}px`;
  menu.querySelector("input, button")?.focus();
}

// Make a button open a menu, or close it if it is already open. `fill` prepares the menu first.
function menuButton(button, menu, fill = () => {}) {
  let wasOpen = false;
  // The outside click closes the menu before onclick runs, so look at it earlier.
  button.onpointerdown = () => { wasOpen = menu.matches(":popover-open") && menu.owner === button; };
  button.onclick = () => {
    const close = wasOpen;
    wasOpen = false;
    menu.hidePopover();
    if (close) return;
    fill();
    menu.owner = button;
    openMenu(button, menu);
  };
  return button;
}

const closeMenu = () => $("menu").hidePopover();
document.querySelector(".grid").addEventListener("scroll", closeMenu);
addEventListener("resize", closeMenu);

// --- Tables

async function loadTables() {
  try {
    const tables = await api("GET", "/tables");
    $("tables").replaceChildren(...tables.map((t) => {
      const button = el("button", { type: "button", className: "quiet", textContent: t.name, title: t.path });
      button.onclick = () => openTable(t, button);
      if (current?.table.id === t.id) button.ariaCurrent = "page";
      return el("li", {}, button);
    }));
  } catch (err) {
    showError(err);
  }
}

let types = []; // column types, loaded once by init()
const TYPE_LABELS = {
  str: "Text", int: "Whole number", float: "Decimal", bool: "True / false", enum: "Choice", formula: "Formula", date: "Date",
};
const typeOptions = (selected) => types.map((t) =>
  el("option", { value: t, textContent: TYPE_LABELS[t] ?? t, selected: t === selected }));

let current = null; // { table, data }

async function openTable(table, button) {
  document.querySelectorAll("#tables button").forEach((node) => { node.ariaCurrent = null; });
  button.ariaCurrent = "page";
  $("title").textContent = table.name;
  $("count").textContent = "";
  $("grid").replaceChildren();
  $("add-column-open").hidden = true;
  current = null;
  await tableOp(table, "/table/open", {});
}

// POST a single-table op and re-render with the returned table data; resolves to whether it worked.
async function tableOp(table, url, body) {
  showError(null);
  try {
    const data = await api("POST", url, { table_id: table.id, ...body });
    current = { table, data };
    render(data);
    return true;
  } catch (err) {
    showError(err);
    if (current) render(current.data); // undo optimistic UI changes
    return false;
  }
}

const letter = (i) => String.fromCharCode(65 + i);

function render({ columns, rows }) {
  const head = el("tr", {}, el("th", { className: "row", ariaLabel: "Row" }), ...columns.map(columnHeader));
  // One extra empty row at the bottom: typing into it appends a row.
  const all = columns.length ? [...rows, columns.map(() => null)] : rows;
  const body = all.map((row, r) => el("tr", {},
    rowHeader(r + 1, r < rows.length),
    ...row.map((v, c) => cellView(`${letter(c)}${r + 1}`, v, columns[c]))));
  $("grid").replaceChildren(el("thead", {}, head), el("tbody", {}, ...body));
  $("count").textContent = `${rows.length} ${rows.length === 1 ? "row" : "rows"}`;
  $("add-column-open").hidden = false;
}

function rowHeader(row, deletable) {
  const { table } = current;
  const del = deletable && el("button", {
    type: "button",
    textContent: "×",
    title: `Delete row ${row}`,
    ariaLabel: `Delete row ${row}`,
    onclick: () => confirm(`Delete row ${row}?`) && tableOp(table, "/table/rows/delete", { row }),
  });
  return el("th", { className: "row", scope: "row" }, el("div", {}, String(row), ...(del ? [del] : [])));
}

// --- Cells

const COLORS = {
  Green: "#1fb26b", Yellow: "#e5b800", Red: "#e5484d", Blue: "#2f7de9", Purple: "#8b5cf6", Orange: "#f0761b", Gray: "#8a93a1",
};
// Values without a saved color get a preset by their position among the column's (sorted) values.
const colorOf = (value, { values, colors }) =>
  colors[value] ?? Object.values(COLORS)[Math.max(0, values.indexOf(value)) % Object.keys(COLORS).length];
// Colors are mixed into the page background, so the default text color stays readable on any of them in both themes.
function paint(node, color) {
  node.style.background = color ? `color-mix(in srgb, ${color} 35%, var(--bg))` : "";
  return node;
}

// Booleans look and are picked like choices, with fixed colors.
const BOOL = { values: ["true", "false"], colors: { true: COLORS.Green, false: COLORS.Red } };

function enumCell(cell, value, column) {
  const { name, values } = column;
  const { table } = current;
  const button = el("button", {
    type: "button",
    className: value ? "tag" : "tag unset",
    textContent: value || `Set ${name.toLowerCase()}`,
    title: cell,
    ariaLabel: `${name}, ${cell}: ${value || "not set"}`,
  });
  if (value) paint(button, colorOf(value, column));
  menuButton(button, $("menu"), () => {
    const pick = (v) => () => {
      closeMenu();
      if (v !== (value ?? "")) tableOp(table, "/table/cells/set", { cell, value: v });
    };
    $("menu").className = "menu options";
    $("menu").replaceChildren(
      ...values.map((v) => el("button", { type: "button", onclick: pick(v) },
        paint(el("span", { className: "tag", textContent: v }), colorOf(v, column)))),
      el("button", { type: "button", onclick: pick("") }, el("span", { className: "tag", textContent: "None" })),
    );
  });
  return el("td", { className: "enum" }, button);
}

// A link for text that is a web address, else null. GitHub repositories are shown as owner/name.
function linkFor(text) {
  if (!/^https?:\/\/\S+$/i.test(text) || !URL.canParse(text)) return null;
  const label = text.replace(/^https?:\/\/(www\.)?/i, "").replace(/\/$/, "");
  return el("a", {
    href: text,
    target: "_blank",
    rel: "noopener noreferrer",
    title: text,
    contentEditable: "false",
    textContent: label.replace(/^github\.com\/([^/?#]+\/[^/?#]+)$/i, "$1"),
    onmousedown: (e) => e.preventDefault(), // don't start editing the cell
  });
}

function cellView(cell, value, column) {
  const { type } = column;
  if (type === "enum") return enumCell(cell, value, column);
  // As a string: `false` would pass for an empty cell.
  if (type === "bool") return enumCell(cell, value === null ? null : String(value), { ...column, ...BOOL });
  const { table } = current;
  const text = value === null ? "" : String(value);
  const td = el("td", { contentEditable: "plaintext-only", title: cell });
  const show = () => td.replaceChildren((type === "str" && linkFor(text)) || text);
  show();
  // Text the edit starts from, null when not editing. Formula and date cells show another value than the raw one,
  // which is fetched on focus.
  const hasRaw = type === "formula" || type === "date";
  let raw = null;
  const edit = (value) => {
    raw = value;
    if (td.textContent === raw && !td.firstElementChild) return;
    td.textContent = raw;
    getSelection().selectAllChildren(td);
    getSelection().collapseToEnd();
  };
  td.onfocus = async () => {
    if (raw !== null) return;
    if (!hasRaw) return edit(text);
    try {
      const { value } = await api("POST", "/table/cells/raw", { table_id: table.id, cell });
      if (document.activeElement !== td || raw !== null) return; // left the cell, or already loaded
      edit(value ?? "");
    } catch (err) {
      showError(err);
      td.blur();
    }
  };
  td.onbeforeinput = (e) => { if (raw === null) e.preventDefault(); }; // no typing until the raw value is there
  td.onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); td.blur(); }
    if (e.key === "Escape") { if (raw !== null) td.textContent = raw; td.blur(); }
  };
  td.onblur = () => {
    if (raw === null) return;
    const changed = td.textContent !== raw;
    raw = null;
    if (changed) return tableOp(table, "/table/cells/set", { cell, value: td.textContent });
    show();
  };
  return td;
}

// --- Columns

document.querySelectorAll("dialog .cancel").forEach((button) => { button.onclick = () => button.closest("dialog").close(); });

// Show a dialog; resolves to whether it was confirmed.
function ask(dialog) {
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => { dialog.onclose = () => resolve(dialog.returnValue === "ok"); });
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// Fill the color menu: presets, a custom color, or automatic (null). `pick` gets the chosen one.
function fillColors(color, pick) {
  const option = (name, value) => el("button", {
    type: "button",
    ariaPressed: String(value === color),
    onclick: () => { pick(value); $("colors").hidePopover(); },
  }, paint(el("span", { className: "tag", textContent: name }), value));
  const custom = el("input", { type: "color", value: color ?? COLORS.Gray, oninput: () => pick(custom.value) });
  $("colors").replaceChildren(
    ...Object.entries(COLORS).map(([name, value]) => option(name, value)),
    option("Automatic", null),
    el("label", {}, "Custom", custom),
  );
}
$("enum-list").addEventListener("scroll", () => $("colors").hidePopover());

// One value in the allowed values dialog. `value` is the saved one ("" for a new one), used by `count` rows;
// `color` is null if none was picked.
function enumItem(value, count, color = null) {
  const input = el("input", { value, ariaLabel: value ? `Rename ${value}` : "New value" });
  const note = el("small");
  const remove = el("button", { type: "button", className: "quiet" });
  const swatch = el("button", { type: "button" });
  const item = el("li", {}, swatch, input, remove, note);
  Object.assign(item, { saved: value, count, input, color, removed: false }); // not `value`: on an <li> that is a number
  const update = () => {
    item.className = item.removed ? "removed" : "";
    input.disabled = item.removed;
    remove.textContent = item.removed ? "Undo" : "Remove";
    paint(swatch, item.color).className = item.color ? "swatch" : "swatch auto";
    swatch.disabled = item.removed;
    const preset = Object.keys(COLORS).find((name) => COLORS[name] === item.color);
    swatch.title = `Color: ${preset ?? item.color ?? "Automatic"}`;
    swatch.ariaLabel = `${swatch.title}, ${input.value || "new value"}`;
    remove.ariaLabel = `${remove.textContent} ${input.value || "new value"}`;
    const renamed = value && input.value.trim() !== value;
    note.textContent = !count ? "" : item.removed ? `${plural(count, "row")} will be left empty`
      : renamed ? `Renames "${value}" in ${plural(count, "row")}` : `Used in ${plural(count, "row")}`;
  };
  menuButton(swatch, $("colors"), () => fillColors(item.color, (picked) => { item.color = picked; update(); }));
  input.oninput = () => {
    $("enum-list").querySelectorAll("input").forEach((other) => other.setCustomValidity(""));
    update();
  };
  input.onkeydown = (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    e.preventDefault(); // would save
    addEnumItem();
  };
  remove.onclick = () => {
    if (!count) { // nothing is lost, so nothing to undo
      const next = item.nextElementSibling ?? item.previousElementSibling;
      item.remove();
      return (next?.input ?? $("enum-add")).focus();
    }
    item.removed = !item.removed;
    update();
  };
  update();
  return item;
}

// Add an empty item, or go to the one that's already there.
function addEnumItem() {
  const items = [...$("enum-list").children];
  let item = items.find((i) => !i.saved && !i.input.value.trim());
  if (!item) $("enum-list").append(item = enumItem("", 0));
  item.input.focus();
}
$("enum-add").onclick = addEnumItem;

// The new name of an item; an unchanged one is kept as is, even if it has spaces around it.
const enumName = ({ saved, input }) => (input.value === saved ? saved : input.value.trim());

// Mark empty and repeated names; returns whether there are none.
function checkEnumItems() {
  const seen = new Set();
  for (const item of $("enum-list").children) {
    if (item.removed) continue;
    const name = enumName(item);
    const problem = !name && item.saved ? "Enter a name, or remove the value"
      : seen.has(name) ? "This value is already in the list" : "";
    item.input.setCustomValidity(problem);
    if (problem) return item.input.reportValidity();
    if (name) seen.add(name);
  }
  return true;
}
$("enum-values").querySelector("form").onsubmit = (e) => { if (!checkEnumItems()) e.preventDefault(); };

// Edit a column's allowed values and save them; resolves to false if cancelled or rejected.
async function editEnum(table, name) {
  const { columns, rows } = current.data;
  const col = columns.findIndex((c) => c.name === name);
  const { type, values, colors } = columns[col];
  const counts = new Map();
  // Text and enum columns hold their raw values; start from those when making a text column an enum.
  if (type === "str" || type === "enum") {
    for (const row of rows) if (row[col] !== null) counts.set(row[col], (counts.get(row[col]) ?? 0) + 1);
  }
  const old = values?.length ? values : [...counts.keys()].sort();
  $("enum-list").replaceChildren(...old.map((v) => enumItem(v, counts.get(v) ?? 0, colors?.[v])));
  if (!old.length) $("enum-list").append(enumItem("", 0));
  if (!(await ask($("enum-values")))) return false;

  const items = [...$("enum-list").children];
  const kept = items.filter((i) => !i.removed && enumName(i));
  const names = kept.map(enumName);
  const changes = new Map(items.filter((i) => i.count && (i.removed || enumName(i) !== i.saved))
    .map((i) => [i.saved, i.removed ? "" : enumName(i)]));
  if (changes.size) {
    // Rows can only hold allowed values, so allow both old and new ones while they change.
    const cells = Object.fromEntries(rows.flatMap((row, r) =>
      (changes.has(row[col]) ? [[`${letter(col)}${r + 1}`, changes.get(row[col])]] : [])));
    if (!(await tableOp(table, "/table/enums/set", { name, values: [...old, ...names] }))) return false;
    if (!(await tableOp(table, "/table/cells/set-many", { cells }))) return false;
  }
  if (!(await tableOp(table, "/table/enums/set", { name, values: names }))) return false;
  const picked = Object.fromEntries(kept.filter((i) => i.color).map((i) => [enumName(i), i.color]));
  if (!(await tableOp(table, "/table/enums/colors/set", { name, colors: picked }))) return false;
  const automatic = kept.filter((i) => !i.color).map(enumName);
  return tableOp(table, "/table/enums/colors/delete", { name, values: automatic });
}

// Let the user pick a date column's parts; resolves to null if cancelled.
async function pickDateParts(parts = []) {
  const dialog = $("date-parts");
  const boxes = [...dialog.querySelectorAll("input")];
  boxes.forEach((box) => {
    box.checked = parts.includes(box.value);
    // A timestamp includes the other parts, so it can't be combined with them.
    box.onchange = () => boxes.forEach((other) => {
      if (box.checked && (box.value === "timestamp") !== (other.value === "timestamp")) other.checked = false;
    });
  });
  return (await ask(dialog)) ? boxes.filter((b) => b.checked).map((b) => b.value) : null;
}

async function editDateParts(table, name, parts) {
  const date_parts = await pickDateParts(parts);
  if (date_parts !== null) await tableOp(table, "/table/columns/update", { name, type: "date", date_parts });
}

function columnHeader(column, i) {
  const button = el("button", { type: "button", className: "quiet" },
    el("span", { className: "letter", textContent: letter(i) }), column.name);
  menuButton(button, $("menu"), () => fillColumnMenu(column));
  return el("th", { scope: "col" }, button);
}

function fillColumnMenu({ name, type, date_parts }) {
  const { table } = current;
  // Clicking another control blurs the name field, which saves it: wait for that, so `name` is the current one.
  let renaming = Promise.resolve();
  const action = (run) => async () => {
    closeMenu();
    await renaming;
    return run();
  };
  const input = el("input", {
    value: name,
    onchange: () => {
      const new_name = input.value;
      if (!new_name || new_name === name) return;
      renaming = tableOp(table, "/table/columns/update", { name, new_name }).then((ok) => {
        if (ok) name = new_name;
        else input.value = name;
      });
    },
    onkeydown: (e) => {
      if (e.key === "Enter") { input.blur(); closeMenu(); }
      if (e.key === "Escape") input.value = name; // closing would save it
    },
  });
  const select = el("select", {
    onchange: action(async () => {
      if (select.value === "date") return editDateParts(table, name);
      // An enum needs its values before existing cells can be converted to it.
      if (select.value === "enum" && !(await editEnum(table, name))) return;
      return tableOp(table, "/table/columns/update", { name, type: select.value });
    }),
  }, ...typeOptions(type));
  const extra = type === "enum" ? [["Edit allowed values", () => editEnum(table, name)]]
    : type === "date" ? [["Change date parts", () => editDateParts(table, name, date_parts)]] : [];
  $("menu").className = "menu";
  $("menu").replaceChildren(
    el("label", {}, "Name", input),
    el("label", {}, "Type", select),
    ...extra.map(([textContent, run]) => el("button", { type: "button", textContent, onclick: action(run) })),
    el("button", {
      type: "button",
      className: "danger",
      textContent: "Delete column",
      onclick: action(() => confirm(`Delete column "${name}"?`) && tableOp(table, "/table/columns/delete", { name })),
    }),
  );
}

menuButton($("add-open"), $("add"));
menuButton($("add-column-open"), $("add-column"), () => {
  const { columns } = current.data;
  const at = (i, text) => el("option", { value: letter(i), textContent: `${text} (${letter(i)})` });
  $("add-column").elements.column.replaceChildren(
    ...(columns.length < 26 ? [at(columns.length, "At the end")] : []), // the API only knows columns A-Z
    ...columns.map(({ name }, i) => at(i, `Before ${name}`)),
  );
});

$("add-column").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  const body = Object.fromEntries(new FormData(form));
  if (body.type === "date") {
    body.date_parts = await pickDateParts();
    if (body.date_parts === null) return;
  }
  if (!(await tableOp(current.table, "/table/columns/add", body))) return;
  form.reset();
  form.hidePopover();
};

$("add").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  try {
    await api("POST", "/tables", Object.fromEntries(new FormData(form)));
    form.reset();
    form.hidePopover();
    showError(null);
    loadTables();
  } catch (err) {
    showError(err);
  }
};

// Column types must be there before a table can be opened.
async function init() {
  try {
    types = await api("GET", "/table/columns");
  } catch (err) {
    return showError(err);
  }
  $("add-column").elements.type.append(...typeOptions());
  loadTables();
}

setTheme(document.documentElement.dataset.theme);
init();

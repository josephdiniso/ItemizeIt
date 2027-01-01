"use strict";

const FIELDS = [["MerchantName", "Merchant"], ["Amount", "Amount"], ["SaleDate", "Purchase date"], ["PostDate", "Posted date"]];
const DATE_FORMATS = [["%m/%d/%Y", "12/31/2026"], ["%m/%d/%y", "12/31/26"], ["%Y-%m-%d", "2026-12-31"], ["%d/%m/%Y", "31/12/2026"]];
const OUTPUT_FIELDS = ["MerchantName", "Amount", "SaleDate", "PostDate", "Card Name", "Category", "Notes"];
const main = document.getElementById("main");
const message = document.getElementById("message");
const token = loadToken();
let review = null;
let navigation = 0;
let cancelCategoryDrag = null;

function loadToken() {
  const match = location.hash.match(/token=([\w-]+)/);
  if (match) {
    sessionStorage.setItem("token", match[1]);
    history.replaceState(null, "", location.pathname + location.search);
  }
  return sessionStorage.getItem("token");
}

async function api(method, path, body) {
  const response = await fetch(path, {
    method,
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const isJson = (response.headers.get("Content-Type") || "").startsWith("application/json");
  const data = isJson ? await response.json() : await response.blob();
  if (response.status === 403) {
    throw new Error("This tab is not authorized. If ItemizeIt was restarted, open its latest launch link from the terminal. Refreshing an old tab does not renew its access.");
  }
  if (response.status === 404) {
    throw new Error("This server does not support this action. Restart ItemizeIt and open the new browser link.");
  }
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

// Builds elements without HTML parsing, so CSV text is always shown as text.
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else if (value === true) el.setAttribute(key, "");
    else if (value !== false && value != null) el.setAttribute(key, value);
  }
  el.append(...children.flat().filter((child) => child != null && child !== false));
  return el;
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function show(text, isError = false) {
  message.textContent = text;
  message.className = isError ? "error" : "";
}

function render(...children) {
  cancelCategoryDrag?.();
  main.replaceChildren(...children.flat().filter(Boolean));
}

function activePage(page) {
  for (const button of document.querySelectorAll("nav [data-page]")) {
    if (button.dataset.page === page) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
}

function previewTable(headers, rows, columns = {}) {
  const mappings = headers.map((name) => FIELDS.filter(([field]) => columns[field] && columns[field] === name &&
    !(field === "PostDate" && columns.SaleDate === name)));
  function cell(tag, value, mapped = []) {
    return h(tag, { scope: tag === "th" ? "col" : null, class: mapped.length ? "mapped-column" : "",
      "data-fields": mapped.length ? mapped.map(([field]) => field).join(" ") : null },
      mapped.length > 0 && h("span", { class: "mapping-bands", "aria-hidden": "true" },
        mapped.map(([field]) => h("span", { class: `mapping-band mapping-${field}` }))),
      h("span", { class: "cell-value" }, value),
      tag === "th" && h("span", { class: "mapping-badges" },
        mapped.filter(([, label]) => label !== value).map(([field, label]) =>
          h("span", { class: `mapping-badge mapping-${field}` }, label))));
  }
  return h("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-label": "CSV preview" },
    h("table", { class: "preview-table" },
      h("thead", {}, h("tr", {}, headers.map((name, i) => cell("th", name, mappings[i])))),
      h("tbody", {}, rows.map((row) => h("tr", {}, row.map((value, i) =>
        cell("td", value, mappings[i])))))));
}

async function run(action) {
  try {
    await action();
  } catch (error) {
    show(error.message, true);
  }
}

function exportPath(ids) {
  return `/export?statements=${ids.join(",")}`;
}

async function navigate(path, { replace = false, preserveMessage = false } = {}) {
  if (location.pathname + location.search !== path) {
    history[replace ? "replaceState" : "pushState"](null, "", path);
  }
  await renderRoute(preserveMessage);
}

function routeLink(label, path, before = null) {
  return h("a", { href: path, onclick: (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    run(async () => {
      const version = navigation;
      if (before) await before();
      if (version !== navigation) return;
      await navigate(path);
    });
  } }, label);
}

async function renderRoute(preserveMessage = false) {
  const version = ++navigation;
  review = null;
  if (!preserveMessage) show("");
  render(h("p", { class: "muted", role: "status" }, "Loading..."));
  window.scrollTo(0, 0);
  const path = location.pathname;
  const query = new URLSearchParams(location.search);
  try {
    const reviewRoute = path.match(/^\/statements\/(\d+)\/review(?:\/(\d+|done))?$/);
    const statementRoute = path.match(/^\/statements\/(\d+)$/);
    if (path === "/" || path === "/statements") await statementsPage();
    else if (reviewRoute) await reviewPage(Number(reviewRoute[1]), reviewRoute[2], query.get("unreviewed") === "1");
    else if (statementRoute) await transactionsPage(Number(statementRoute[1]));
    else if (path === "/cards") await cardsPage(query.get("edit"));
    else if (path === "/export") {
      const selection = query.get("statements") || "";
      if (!/^\d+(,\d+)*$/.test(selection)) throw new Error("Select statements before exporting.");
      await exportPage(selection.split(",").map(Number));
    } else throw new Error("This page does not exist.");
  } catch (error) {
    if (version !== navigation) return;
    render(h("h2", {}, "Unable to open this page"),
      h("p", { class: "error", role: "alert" }, error.message),
      routeLink("Back to statements", "/statements"));
  }
}

async function statementsPage() {
  const version = navigation;
  review = null;
  activePage("statements");
  const [statements, configs] = await Promise.all([api("GET", "/api/statements"), api("GET", "/api/configs")]);
  if (version !== navigation) return;
  const file = h("input", { type: "file", accept: ".csv,text/csv", required: true });
  const card = h("select", {},
    h("option", { value: "" }, "Standard columns (no card)"),
    configs.map((c) => h("option", { value: c.name }, c.config["Card Name"])));
  const selectedIds = () => statements.filter((s, i) => selections[i].checked).map((s) => s.id);
  const selectAll = h("input", { type: "checkbox", "aria-label": "Select all statements", onchange: () => {
    selections.forEach((input) => { input.checked = selectAll.checked; });
    updateSelection();
  } });
  const selections = statements.map((s) => h("input", {
    type: "checkbox", "aria-label": `Select ${s.name}`, onchange: updateSelection,
  }));
  const selectedCount = h("span", { class: "muted" }, "No statements selected");
  const exportButton = h("button", {
    class: "primary", disabled: true, onclick: () => run(() => navigate(exportPath(selectedIds()))),
  }, "Preview & export");
  function updateSelection() {
    const count = selectedIds().length;
    selectAll.checked = count === statements.length;
    selectAll.indeterminate = count > 0 && count < statements.length;
    selectedCount.textContent = `${plural(count, "statement")} selected`;
    exportButton.disabled = count === 0;
  }
  render(
    h("h2", {}, "Import a statement"),
    h("form", { class: "import-form", onsubmit: (e) => { e.preventDefault(); run(() => importFile(file, card.value)); } },
      h("label", {}, "Statement file", file),
      h("label", {}, "Card", card),
      h("button", { type: "submit", class: "primary" }, "Import")),
    h("h2", {}, "Statements"),
    statements.length === 0 ? h("p", { class: "muted" }, "No statements yet. Import one above.") :
      h("div", { class: "table-scroll" }, h("table", { class: "statement-table" },
        h("thead", {}, h("tr", {}, h("th", {}, selectAll), h("th", {}, "Statement"), h("th", {}, "Card"),
          h("th", {}, "Progress"), h("th", {}, "Actions"))),
        h("tbody", {}, statements.map((s, i) => {
          const name = h("td", { class: "statement-name" }, routeLink(s.name, `/statements/${s.id}`));
          const rename = h("button", { onclick: () => renameStatement(s, name, selections[i], rename) }, "Rename");
          return h("tr", {},
            h("td", {}, selections[i]), name, h("td", {}, s.card || "—"),
            h("td", {}, `${s.categorized} of ${s.total} done`),
            h("td", {}, h("button", { onclick: () => run(() => navigate(`/statements/${s.id}/review`)) }, "Review"),
              h("button", { onclick: () => run(() => navigate(`/statements/${s.id}`)) }, "Transactions"),
              rename,
              h("button", { class: "remove-statement", onclick: () => run(() => removeStatement(s.id, s.name)) }, "Remove")));
        })))),
    statements.length > 0 && h("div", { class: "export-toolbar" }, selectedCount, exportButton),
  );
}

function renameStatement(statement, cell, selection, renameButton) {
  const input = h("input", { type: "text", value: statement.name, "aria-label": "Statement name",
    onkeydown: (event) => {
      if (event.key === "Escape" && !input.disabled) { event.preventDefault(); close(); }
    },
    oninput: () => { error.textContent = ""; input.removeAttribute("aria-invalid"); },
  });
  const error = h("p", { class: "error", role: "alert" });
  const save = h("button", { type: "submit", class: "primary" }, "Save");
  const cancel = h("button", { type: "button", onclick: close }, "Cancel");
  function close() {
    cell.replaceChildren(routeLink(statement.name, `/statements/${statement.id}`));
    renameButton.disabled = false;
    if (cell.isConnected) renameButton.focus();
  }
  const form = h("form", { class: "statement-rename", "aria-label": "Rename statement", onsubmit: async (event) => {
    event.preventDefault();
    if (input.disabled) return;
    const name = input.value.trim();
    if (!name) {
      error.textContent = "Enter a statement name.";
      input.setAttribute("aria-invalid", "true");
      input.focus();
      return;
    }
    if (name === statement.name) { close(); return; }
    input.disabled = save.disabled = cancel.disabled = true;
    save.textContent = "Saving...";
    error.textContent = "";
    try {
      await api("PUT", `/api/statements/${statement.id}`, { name });
      statement.name = name;
      selection.setAttribute("aria-label", `Select ${name}`);
      close();
    } catch (failure) {
      error.textContent = failure.message;
    } finally {
      input.disabled = save.disabled = cancel.disabled = false;
      save.textContent = "Save";
    }
  } }, input, h("div", { class: "statement-rename-actions" }, save, cancel), error);
  renameButton.disabled = true;
  cell.replaceChildren(form);
  input.focus();
  input.select();
}

async function removeStatement(id, name) {
  if (!confirm(`Remove "${name}" and transactions used only by this statement? Shared transactions and exported CSV files will stay unchanged.`)) return;
  await api("DELETE", `/api/statements/${id}`);
  show(`Removed ${name}.`);
  await statementsPage();
}

async function importFile(input, config) {
  const file = input.files[0];
  if (!file) throw new Error("Choose a statement file first.");
  const result = await api("POST", "/api/statements", { name: file.name, text: await file.text(), config: config || null });
  const skipped = result.duplicates.length ? ` Skipped ${plural(result.duplicates.length, "duplicate")}.` : "";
  show(`Imported ${plural(result.new, "new transaction")}.${skipped}`);
  await navigate(`/statements/${result.id}/review`, { preserveMessage: true });
}

async function exportPage(ids) {
  const version = navigation;
  review = null;
  activePage("statements");
  show("");
  const settings = await api("GET", "/api/export/settings");
  if (version !== navigation) return;
  const destination = h("input", { type: "text", id: "export-path", value: settings.path, required: true });
  const mode = h("select", { id: "export-mode" },
    h("option", { value: "new" }, "New CSV (do not overwrite)"),
    h("option", { value: "overwrite" }, "New CSV (can overwrite)"),
    h("option", { value: "append" }, "Append to CSV"));
  const output = h("div", { class: "export-preview" });
  const previewButton = h("button", { type: "submit" }, "Preview CSV");
  let revision = 0;
  let exporting = false;

  function invalidate() {
    revision++;
    output.replaceChildren(h("p", { class: "hint" }, "Preview again to use this destination."));
  }
  destination.addEventListener("input", invalidate);
  mode.addEventListener("change", invalidate);

  async function preview() {
    if (exporting) return;
    const request = ++revision;
    const selection = { statements: ids, path: destination.value, mode: mode.value };
    show("");
    output.replaceChildren(h("p", { class: "hint", role: "status" }, "Preparing preview..."));
    let result;
    try {
      result = await api("POST", "/api/export/preview", selection);
    } catch (error) {
      if (request === revision) output.replaceChildren(h("p", { class: "error", role: "alert" }, error.message));
      return;
    }
    if (request !== revision) return;
    selection.path = result.path;
    destination.value = result.path;
    const edits = result.rows.map((row) => ({
      id: row.id,
      category: h("input", { class: "export-category", type: "text", value: row.fields[5], required: true,
        "aria-label": `Category for ${row.fields[0]}` }),
      notes: h("textarea", { class: "export-notes", rows: 2, "aria-label": `Notes for ${row.fields[0]}` }, row.fields[6]),
    }));
    const totals = h("section", { class: "export-totals", "aria-label": "Totals by category" });
    function updateTotals() {
      const amounts = categoryTotals(result.rows, edits.map((row) => row.category.value));
      totals.replaceChildren(h("h3", {}, "Totals by category"),
        h("div", { class: "totals-grid" },
          amounts.categories.map(({ name, amount }) => h("div", { class: "category-total" },
            h("span", {}, name), h("strong", {}, amount))),
          h("div", { class: "category-total grand-total" }, h("span", {}, "Total"), h("strong", {}, amounts.total))));
    }
    edits.forEach((row) => row.category.addEventListener("input", updateTotals));
    updateTotals();
    const exportButton = h("button", { type: "submit", class: "primary" }, "Export CSV");
    const actions = h("div", { class: "form-actions" }, exportButton);
    const form = h("form", { onsubmit: (event) => {
      event.preventDefault();
      if (exporting || request !== revision) return;
      run(async () => {
        exporting = true;
        let completed = false;
        const editControls = edits.flatMap((row) => [row.category, row.notes]);
        for (const control of [destination, mode, previewButton, exportButton, ...editControls]) control.disabled = true;
        try {
          const saved = await api("POST", "/api/export", { ...selection,
            rows: edits.map((row) => ({ id: row.id, category: row.category.value, notes: row.notes.value })) });
          show(`Exported ${plural(saved.added, "reviewed transaction")} to ${saved.path}.`);
          completed = true;
          revision++;
          actions.replaceChildren(h("button", { type: "button", onclick: () => run(downloadExport) }, "Download exported file"),
            h("button", { type: "button", onclick: () => run(() => navigate("/statements")) }, "Statements"));
        } finally {
          exporting = false;
          for (const control of [destination, mode, previewButton, exportButton]) control.disabled = false;
          for (const control of editControls) control.disabled = completed;
        }
      });
    } },
      h("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-label": "Export preview" },
        h("table", { class: "export-table" },
          h("thead", {}, h("tr", {}, OUTPUT_FIELDS.map((field) => h("th", { scope: "col" }, field)))),
          h("tbody", {}, result.rows.map((row, i) => h("tr", {},
            row.fields.slice(0, 5).map((value) => h("td", {}, value)),
            h("td", {}, edits[i].category), h("td", {}, edits[i].notes)))))),
      actions);
    output.replaceChildren(
      h("div", { class: "section-heading" }, h("h3", {}, "Output preview"),
        h("p", { class: "hint" }, `${plural(result.rows.length, "reviewed transaction")} to write. ${result.present} already in the destination.`)),
      ...(result.rows.length ? [totals] : []),
      result.rows.length ? form : h("p", { class: "empty-state" }, "No new reviewed transactions to export."));
  }

  render(
    h("div", { class: "page-heading" },
      h("div", {}, h("h2", {}, "Export statements"), h("p", { class: "muted" }, `${plural(ids.length, "statement")} selected`)),
      h("button", { onclick: () => run(() => navigate("/statements")) }, "Back to statements")),
    h("form", { class: "export-settings", onsubmit: (event) => { event.preventDefault(); run(preview); } },
      h("div", { class: "form-grid" },
        h("label", {}, "CSV path on this computer", destination),
        h("label", {}, "Write mode", mode)),
      h("p", { class: "hint" }, "New CSV (can overwrite) replaces the entire file. Append keeps existing rows and adds only transactions not already present."),
      previewButton),
    h("p", { class: "hint" }, "Only categorized transactions are exported. Skipped entries are excluded. Category and Notes edits below affect this CSV only."),
    output,
  );
}

function categoryTotals(rows, categories) {
  const precision = rows.reduce((max, row) => Math.max(max, (row.fields[1].split(".")[1] || "").length), 2);
  const totals = new Map();
  let total = 0n;
  rows.forEach((row, i) => {
    const amount = row.fields[1];
    const [whole, fraction = ""] = amount.replace(/^[+-]/, "").split(".");
    const value = BigInt(whole + fraction.padEnd(precision, "0")) * (amount.startsWith("-") ? -1n : 1n);
    const category = categories[i].trim() || "No category";
    totals.set(category, (totals.get(category) || 0n) + value);
    total += value;
  });
  function format(value) {
    const digits = (value < 0n ? -value : value).toString().padStart(precision + 1, "0");
    return `${value < 0n ? "-" : ""}${digits.slice(0, -precision)}.${digits.slice(-precision)}`;
  }
  return { categories: [...totals].map(([name, amount]) => ({ name, amount: format(amount) })), total: format(total) };
}

async function downloadExport() {
  const url = URL.createObjectURL(await api("GET", "/api/export"));
  h("a", { href: url, download: "itemized.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function transactionsPage(id) {
  const version = navigation;
  activePage("statements");
  const [rows, statements, categories] = await Promise.all([
    api("GET", `/api/statements/${id}/rows`), api("GET", "/api/statements"), api("GET", "/api/categories"),
  ]);
  if (version !== navigation) return;
  const statement = statements.find((s) => s.id === id);
  if (!statement) throw new Error(`No statement ${id}.`);
  const progress = h("p", { class: "muted", role: "status" });
  function updateProgress() {
    progress.textContent = `${rows.filter((row) => row.category).length} of ${rows.length} categorized`;
  }
  updateProgress();
  const tableRows = rows.map((row) => {
    const reviewStatus = h("span", { class: "review-status" }, row.category ? "Reviewed" : "Unreviewed");
    const category = h("select", { "aria-label": `Category for ${row.merchant}` },
      h("option", { value: "" }, "Unreviewed (excluded)"),
      categories.filter((c) => !c.hidden || c.name === row.category).map((c) =>
        h("option", { value: c.name }, c.hidden ? `${c.name} (hidden)` : c.name)));
    category.value = row.category || "";
    const notes = h("input", { type: "text", value: row.notes, "aria-label": `Notes for ${row.merchant}`,
      onkeydown: (event) => {
        if (event.key === "Enter") { event.preventDefault(); run(saveRow); }
      } });
    const status = h("span", { class: "hint row-status", role: "status" });
    const save = h("button", { type: "button", disabled: true, onclick: () => run(saveRow) }, "Save");
    let pending = null;
    const dirty = () => category.value !== (row.category || "") || notes.value.trim() !== row.notes;
    function changed() {
      save.disabled = !dirty();
      status.className = "hint row-status";
      status.textContent = dirty() ? "Unsaved" : "";
    }
    category.addEventListener("change", changed);
    notes.addEventListener("input", changed);
    async function saveRow() {
      if (pending) return pending;
      if (!dirty()) return;
      const body = { category: category.value || null, notes: notes.value };
      category.disabled = notes.disabled = save.disabled = true;
      status.textContent = "Saving...";
      pending = (async () => {
        try {
          const saved = await api("PUT", `/api/transactions/${row.id}`, body);
          Object.assign(row, saved);
          for (const option of [...category.options]) {
            if (option.value !== row.category && categories.some((c) => c.hidden && c.name === option.value)) option.remove();
          }
          category.value = row.category || "";
          notes.value = row.notes;
          tr.className = `transaction-row transaction-${row.category ? "reviewed" : "unreviewed"}`;
          reviewStatus.textContent = row.category ? "Reviewed" : "Unreviewed";
          status.className = "hint row-status";
          status.textContent = "Saved";
          updateProgress();
        } catch (error) {
          status.className = "error row-status";
          status.textContent = error.message;
          throw error;
        } finally {
          category.disabled = notes.disabled = false;
          save.disabled = !dirty();
          pending = null;
        }
      })();
      return pending;
    }
    const path = `/statements/${id}/review/${row.id}`;
    const tr = h("tr", { class: `transaction-row transaction-${row.category ? "reviewed" : "unreviewed"}`,
      "data-transaction": row.id, onclick: (event) => {
      if (event.target.closest("a, button, input, select, textarea, label")) return;
      run(async () => { await saveRow(); if (version === navigation) await navigate(path); });
    } },
      h("td", {}, routeLink(row.merchant, path, saveRow), reviewStatus),
      h("td", {}, row.sale_date), h("td", { class: "transaction-amount" }, row.amount),
      h("td", {}, category), h("td", {}, notes), h("td", {}, save, status));
    return tr;
  });
  render(
    h("div", { class: "page-heading" },
      h("div", {}, h("h2", {}, statement.name), h("p", { class: "muted" }, statement.card || "Standard columns")),
      h("button", { onclick: () => run(() => navigate("/statements")) }, "Statements")),
    h("div", { class: "export-toolbar" }, progress,
      h("div", { class: "row" },
        h("button", { class: "primary", onclick: () => run(() => navigate(`/statements/${id}/review`)) }, "Resume review"),
        h("button", { onclick: () => run(() => navigate(exportPath([id]))) }, "Preview & export"))),
    h("p", { class: "hint" }, "Save Category and Notes changes to your statement. Click a transaction to save its edits and open it in review."),
    rows.length ? h("div", { class: "table-scroll", tabindex: "0", role: "region", "aria-label": "Statement transactions" },
      h("table", { class: "transactions-table" },
        h("thead", {}, h("tr", {}, ["Merchant", "Purchase date", "Amount", "Category", "Notes", "Save changes"].map((name) =>
          h("th", { scope: "col" }, name)))),
        h("tbody", {}, tableRows))) : h("p", { class: "empty-state" }, "This statement has no transactions."),
  );
}

async function reviewPage(id, position, onlyUnreviewed = false) {
  const version = navigation;
  activePage("statements");
  const [rows, statements] = await Promise.all([api("GET", `/api/statements/${id}/rows`), api("GET", "/api/statements")]);
  if (version !== navigation) return;
  const statement = statements.find((s) => s.id === id);
  if (!statement) throw new Error(`No statement ${id}.`);
  const first = rows.findIndex((row) => !row.category);
  const index = position === "done" ? rows.length : position ? rows.findIndex((row) => row.id === Number(position)) :
    first < 0 ? rows.length : first;
  if (index < 0) throw new Error("This transaction is not in the statement.");
  review = { id, card: statement.card, rows, index, active: [], suggestion: null, onlyUnreviewed };
  if (onlyUnreviewed && index < rows.length && rows[index].category) {
    review.index = reviewIndex(review, index, 1);
    if (review.index === rows.length) review.index = reviewIndex(review, 0, 1);
  }
  await drawReview();
}

function reviewIndex(current, start, step) {
  for (let index = start; index >= 0 && index < current.rows.length; index += step) {
    if (!current.onlyUnreviewed || !current.rows[index].category) return index;
  }
  return step > 0 ? current.rows.length : -1;
}

function reviewFilter(current) {
  return h("button", { type: "button", class: "review-filter", "aria-label": "Only unreviewed",
    "aria-pressed": String(current.onlyUnreviewed), onclick: (event) => {
      const button = event.currentTarget;
      run(async () => {
        if (review !== current || current.busy) return;
        const index = current.index;
        const draft = index < current.rows.length ? reviewDraft() : {};
        current.busy = true;
        button.disabled = true;
        try {
          await current.orderEditor?.flush();
          if (review !== current) return;
          current.onlyUnreviewed = !current.onlyUnreviewed;
          current.index = reviewIndex(current, index, 1);
          if (current.index === current.rows.length) current.index = reviewIndex(current, 0, 1);
          await drawReview(current.index === index ? draft : {});
          if (review === current) document.querySelector(".review-filter")?.focus({ preventScroll: true });
        } finally {
          current.busy = false;
          button.disabled = false;
        }
    }); } }, "Only unreviewed",
    h("span", { class: "review-filter-state", "aria-hidden": "true" }, current.onlyUnreviewed ? "On" : "Off"));
}

async function drawReview(draft = {}) {
  if (!review) return;
  const current = review;
  const { id, rows, index, onlyUnreviewed } = current;
  const query = onlyUnreviewed ? "?unreviewed=1" : "";
  const previous = reviewIndex(current, index - 1, -1);
  if (index >= rows.length) {
    history.replaceState(null, "", `/statements/${id}/review/done${query}`);
    render(
      reviewFilter(current),
      h("section", { class: "completion" },
        h("span", { class: "completion-mark", "aria-hidden": "true" }, rows.some((row) => !row.category) ? "→" : "✓"),
        h("p", { class: "eyebrow" }, "Statement review"),
        h("h2", {}, rows.some((row) => !row.category) ? "End of statement" : "All done!"),
        h("p", { class: "muted" }, rows.some((row) => !row.category) ? "You reached the end. Skipped transactions will not be exported." :
          "Every transaction in this statement has a category."),
        h("div", { class: "row" },
          h("button", { class: "primary", onclick: () => run(() => navigate(exportPath([id]))) }, "Preview & export"),
          h("button", { onclick: () => move(-1), disabled: previous < 0 }, "← Back"),
          h("button", { onclick: () => run(() => navigate(`/statements/${id}`)) }, "All transactions"),
          h("button", { onclick: () => run(() => navigate("/statements")) }, "Statements"))));
    return;
  }
  const row = rows[index];
  const [categories, { suggestion }] = await Promise.all([
    api("GET", "/api/categories"), api("GET", `/api/transactions/${row.id}/suggestion`)]);
  if (review !== current || review.index !== index || current.onlyUnreviewed !== onlyUnreviewed) return;
  history.replaceState(null, "", `/statements/${id}/review/${row.id}${query}`);
  review.active = categories.filter((c) => !c.hidden).map((c) => c.name);
  review.suggestion = suggestion;
  const notes = h("input", { type: "text", id: "notes", placeholder: "Optional note", value: draft.notes ?? row.notes });
  const newName = h("input", { type: "text", id: "new-category", placeholder: "New category name",
    value: draft.category ?? "", required: true });
  const categorized = rows.filter((r) => r.category).length;
  render(
    h("div", { class: "page-heading" },
      h("div", {}, h("h2", {}, "Review transactions"), h("p", { class: "muted" }, "One transaction at a time. Everything in its place.")),
      h("div", { class: "row" },
        h("button", { onclick: () => run(() => navigate(`/statements/${id}`)) }, "All transactions"),
        h("button", { onclick: () => run(() => navigate("/statements")) }, "Stop for now"))),
    reviewFilter(current),
    h("div", { class: "review-progress" },
      h("div", { class: "progress-label" },
        h("p", {}, onlyUnreviewed ?
          `Unreviewed transaction ${rows.slice(0, index + 1).filter((r) => !r.category).length} of ${rows.filter((r) => !r.category).length}` :
          `Transaction ${index + 1} of ${rows.length}`),
        h("p", { class: "muted" }, `${categorized} of ${rows.length} categorized`)),
      h("progress", { max: rows.length, value: categorized, "aria-label": "Categorized transactions" })),
    h("div", { class: "review-grid" },
      h("article", { class: `transaction-panel transaction-${row.category ? "reviewed" : "unreviewed"}`,
        "aria-label": "Current transaction" },
        h("p", { class: "eyebrow review-status" }, row.category ? "Reviewed" : "Unreviewed"),
        h("h3", { class: "merchant" }, row.merchant),
        h("p", { class: "amount" }, row.amount),
        h("p", { class: "muted transaction-meta" }, [row.sale_date, review.card].filter(Boolean).join(" · ")),
        row.category && h("p", { class: "current-category" }, `Currently: ${row.category}`),
        h("label", { class: "note-field" }, "Note", notes,
          h("span", { class: "hint" }, "Saved when you choose a category."))),
      h("section", { class: "category-panel", "aria-labelledby": "category-heading" },
        h("div", { class: "category-heading" }, h("h3", { id: "category-heading" }, "Choose a category"),
          h("button", { class: "reorder-toggle", "aria-pressed": String(!!review.reordering),
            onclick: () => run(toggleCategoryOrder) }, review.reordering ? "Done" : "Reorder")),
        h("p", { class: "hint" }, review.reordering ? "Drag a category or use the arrows. Changes save automatically." :
          "Choose one to save and move to the next transaction."),
        suggestion && !review.reordering && h("button", { class: "primary suggestion", onclick: () => run(() => choose("choose", suggestion)) },
          h("span", {}, `Use suggestion: ${suggestion}`), h("kbd", { "aria-hidden": "true" }, "Enter")),
        h("div", { class: `choices${review.reordering ? " reordering" : ""}` }, review.active.map((name, i) =>
          h("div", { class: `category-choice${row.category === name ? " selected" : ""}`,
            "data-category": name,
          },
            review.reordering ? h("button", { type: "button", class: "category-order-name drag-handle",
              "aria-label": `Reorder ${name}`, title: "Drag or use Up and Down arrow keys",
              onkeydown: (event) => {
                if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
                event.preventDefault();
                reorderCategory(name, current.active.indexOf(name) + (event.key === "ArrowUp" ? -1 : 1));
              } },
              h("span", { "aria-hidden": "true" }, "↕"), h("kbd", {}, String(i + 1)), name) :
              h("button", { class: "choose-category", "aria-label": name,
              onclick: () => run(() => choose("choose", name)) },
              i < 9 && h("kbd", { "aria-hidden": "true" }, `${i + 1}`), i < 9 ? "  " : "", h("span", {}, name)),
            review.reordering ? h("span", { class: "order-controls" },
              h("button", { "aria-label": `Move ${name} earlier`, disabled: i === 0,
                onclick: () => reorderCategory(name, current.active.indexOf(name) - 1) }, "↑"),
              h("button", { "aria-label": `Move ${name} later`, disabled: i === review.active.length - 1,
                onclick: () => reorderCategory(name, current.active.indexOf(name) + 1) }, "↓")) :
              h("button", { class: "hide-category", "aria-label": `Hide ${name}`, title: `Hide ${name}`,
              onclick: () => run(() => hideCategory(name)) }, "×")))),
        review.reordering && h("p", { class: "hint order-status", role: "status" }, "Order saved"),
        h("form", { class: "new-category", onsubmit: (e) => { e.preventDefault(); run(() => choose("create", newName.value)); } },
          h("label", { for: "new-category" }, "Or add a category"),
          h("div", { class: "row" }, newName, h("button", { type: "submit" }, "Add and choose")),
          h("p", { class: "hint category-help" }, "× hides a category without changing past transactions. Add its name again to restore it.")))),
    h("div", { class: "review-footer" },
      h("div", { class: "row" },
        h("button", { onclick: () => move(-1), disabled: previous < 0 }, "← Back"),
        h("button", { onclick: () => run(() => choose("skip")) }, "Skip →")),
      h("p", { class: "hint" }, "Keys: Enter uses the suggestion, 1–9 picks a category, ← goes back, → skips.")),
  );
  if (current.reordering) current.orderEditor = categoryOrderEditor(current);
}

function reviewDraft() {
  return { notes: document.getElementById("notes").value, category: document.getElementById("new-category").value };
}

async function toggleCategoryOrder() {
  if (!review || review.busy) return;
  const current = review;
  const toggle = document.querySelector(".reorder-toggle");
  toggle.disabled = true;
  try {
    await current.orderEditor?.flush();
    if (review !== current) return;
    current.reordering = !current.reordering;
    await drawReview(reviewDraft());
    if (review === current) document.querySelector(".reorder-toggle")?.focus({ preventScroll: true });
  } finally {
    toggle.disabled = false;
  }
}

function reorderCategory(name, index) {
  if (review?.reordering && !review.busy) review.orderEditor.move(name, index);
}

function categoryOrderEditor(current) {
  const list = document.querySelector(".choices.reordering");
  const status = document.querySelector(".order-status");
  const items = new Map([...list.children].map((item) => [item.dataset.category, item]));
  let confirmed = [...current.active];
  let requested = [...confirmed];
  let saveTask = null;
  let drag = null;
  const connected = () => review === current && list.isConnected;

  function arrange(names) {
    if (!connected()) return;
    const focused = document.activeElement;
    const positions = new Map([...items.values()].map((item) => [item, item.getBoundingClientRect().top]));
    for (const item of items.values()) item.getAnimations().forEach((animation) => animation.cancel());
    current.active = [...names];
    list.append(...names.map((name) => items.get(name)));
    names.forEach((name, index) => {
      const item = items.get(name);
      item.querySelector("kbd").textContent = index + 1;
      const buttons = item.querySelectorAll(".order-controls button");
      buttons[0].disabled = index === 0;
      buttons[1].disabled = index === names.length - 1;
      const distance = positions.get(item) - item.getBoundingClientRect().top;
      if (distance && item !== drag?.item && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        item.animate([{ transform: `translateY(${distance}px)` }, { transform: "translateY(0)" }],
          { duration: 180, easing: "ease-out" });
      }
    });
    if (list.contains(focused)) {
      (focused.disabled ? focused.closest(".category-choice").querySelector(".drag-handle") : focused)
        .focus({ preventScroll: true });
    }
  }

  function persist() {
    requested = [...current.active];
    if (saveTask) return saveTask;
    if (JSON.stringify(confirmed) === JSON.stringify(requested)) {
      status.className = "hint order-status";
      status.textContent = "Order saved";
      return;
    }
    saveTask = (async () => {
      try {
        while (JSON.stringify(confirmed) !== JSON.stringify(requested)) {
          const names = [...requested];
          status.className = "hint order-status";
          status.textContent = "Saving order...";
          await api("PUT", "/api/categories/order", { names });
          confirmed = names;
        }
        if (connected()) status.textContent = drag?.ghost ? "Release to save; Escape to cancel" : "Order saved";
      } catch (error) {
        if (connected()) {
          finishDrag(false);
          arrange(confirmed);
          status.className = "error order-status";
          status.textContent = `Order restored. Could not save: ${error.message}`;
        }
      } finally {
        saveTask = null;
      }
    })();
    return saveTask;
  }

  function move(name, index, save = true) {
    const names = [...current.active];
    const from = names.indexOf(name);
    if (from < 0 || index < 0 || index >= names.length || index === from) return;
    names.splice(from, 1);
    names.splice(index, 0, name);
    arrange(names);
    if (save) persist();
  }

  function positionDrag() {
    if (!drag?.ghost) return;
    drag.ghost.style.transform = `translateY(${drag.y - drag.startY}px)`;
    const top = list.getBoundingClientRect().top;
    const others = [...list.children].filter((item) => item !== drag.item);
    const index = others.filter((item) => drag.y > top + item.offsetTop + item.offsetHeight / 2).length;
    move(drag.item.dataset.category, index, false);
  }

  function autoScroll() {
    if (!drag?.ghost) return;
    const edge = 64;
    const distance = drag.y < edge ? -Math.ceil((edge - drag.y) / 5) :
      drag.y > innerHeight - edge ? Math.ceil((drag.y - innerHeight + edge) / 5) : 0;
    if (distance) { window.scrollBy(0, distance); positionDrag(); }
    drag.frame = requestAnimationFrame(autoScroll);
  }

  function finishDrag(save) {
    if (!drag) return;
    const previous = drag;
    drag = null;
    cancelCategoryDrag = null;
    cancelAnimationFrame(previous.frame);
    previous.ghost?.remove();
    previous.item.classList.remove("drag-placeholder");
    current.busy = false;
    document.removeEventListener("keydown", escapeDrag);
    window.removeEventListener("blur", cancelDrag);
    if (list.hasPointerCapture(previous.pointer)) list.releasePointerCapture(previous.pointer);
    if (!save) arrange(previous.names);
    if (connected()) {
      previous.item.querySelector(".drag-handle").focus({ preventScroll: true });
      status.textContent = saveTask ? "Saving order..." : "Order saved";
      if (save && previous.ghost) {
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
          previous.item.animate([{ opacity: 0.5 }, { opacity: 1 }], { duration: 150 });
        }
        persist();
      }
    }
  }
  function cancelDrag() { finishDrag(false); }
  function escapeDrag(event) {
    if (event.key === "Escape") { event.preventDefault(); cancelDrag(); }
  }
  list.addEventListener("pointerdown", (event) => {
    const handle = event.target.closest(".drag-handle");
    if (!handle || !event.isPrimary || event.button !== 0 || drag || current.busy) return;
    event.preventDefault();
    handle.focus({ preventScroll: true });
    drag = { item: handle.closest(".category-choice"), pointer: event.pointerId,
      names: [...current.active], startY: event.clientY, y: event.clientY };
    current.busy = true;
    cancelCategoryDrag = cancelDrag;
    list.setPointerCapture(event.pointerId);
    document.addEventListener("keydown", escapeDrag);
    window.addEventListener("blur", cancelDrag);
  });
  list.addEventListener("pointermove", (event) => {
    if (!drag || event.pointerId !== drag.pointer) return;
    drag.y = event.clientY;
    if (!drag.ghost && Math.abs(drag.y - drag.startY) < 5) return;
    if (!drag.ghost) {
      const rect = drag.item.getBoundingClientRect();
      drag.ghost = drag.item.cloneNode(true);
      drag.ghost.classList.add("category-drag-ghost");
      drag.ghost.setAttribute("aria-hidden", "true");
      drag.ghost.inert = true;
      Object.assign(drag.ghost.style, { top: `${rect.top}px`, left: `${rect.left}px`, width: `${rect.width}px` });
      document.body.append(drag.ghost);
      drag.item.classList.add("drag-placeholder");
      status.className = "hint order-status";
      status.textContent = "Release to save; Escape to cancel";
      autoScroll();
    }
    positionDrag();
  });
  list.addEventListener("pointerup", (event) => { if (event.pointerId === drag?.pointer) finishDrag(true); });
  list.addEventListener("pointercancel", cancelDrag);
  list.addEventListener("lostpointercapture", cancelDrag);
  return { move, flush: () => saveTask };
}

async function hideCategory(name) {
  if (!review || review.busy) return;
  const current = review;
  const draft = reviewDraft();
  current.busy = true;
  try {
    await api("POST", "/api/categories", { name, hidden: true });
    if (review === current) await drawReview(draft);
  } finally {
    current.busy = false;
  }
}

async function choose(command, category) {
  if (!review || review.busy) return;
  const current = review;
  const row = current.rows[current.index];
  const notes = document.getElementById("notes").value.trim();
  current.busy = true;
  try {
    await api("POST", `/api/transactions/${row.id}`, command === "skip" ? { command } : { command, category, notes });
  } finally {
    current.busy = false;
  }
  row.category = command === "skip" ? null : category.trim();
  if (command !== "skip") row.notes = notes;
  if (review !== current) return;
  show("");
  move(1);
}

function move(step) {
  if (!review || review.busy) return;
  const index = reviewIndex(review, review.index + step, step);
  if (index < 0) return;
  review.index = index;
  run(drawReview);
}

document.addEventListener("keydown", (event) => {
  if (!review || review.busy || review.reordering || review.index >= review.rows.length) return;
  if (event.target.closest("input, select, textarea, button")) return;
  if (event.key === "Enter" && review.suggestion) run(() => choose("choose", review.suggestion));
  else if (/^[1-9]$/.test(event.key) && review.active[event.key - 1]) run(() => choose("choose", review.active[event.key - 1]));
  else if (event.key === "ArrowRight") run(() => choose("skip"));
  else if (event.key === "ArrowLeft" && review.index > 0) move(-1);
  else return;
  event.preventDefault();
});

async function cardsPage(editName = null) {
  const version = navigation;
  review = null;
  activePage("cards");
  const configs = await api("GET", "/api/configs");
  if (version !== navigation) return;
  const edit = editName ? configs.find((c) => c.name === editName) : null;
  if (editName && !edit) throw new Error(`No card config '${editName}'.`);
  const savedSample = edit ? (await api("GET", `/api/configs/${encodeURIComponent(edit.name)}/sample`)).text : null;
  if (version !== navigation) return;
  render(
    h("div", { class: "page-heading" },
      h("div", {}, h("h2", {}, "Cards"),
        h("p", { class: "muted" }, "Set up your statement columns once. Reuse them with every import."))),
    configs.length === 0 ? h("p", { class: "empty-state" }, "No cards yet. Add your first card below.") :
      h("div", { class: "table-scroll saved-cards" }, h("table", {},
        h("tr", {}, h("th", {}, "Card"), h("th", {}, "Short name"), h("th")),
        configs.map((c) => h("tr", {},
          h("td", {}, c.config["Card Name"]),
          h("td", {}, c.name),
          h("td", {},
            h("button", { onclick: () => run(() => navigate(`/cards?edit=${encodeURIComponent(c.name)}`)) }, "Edit"),
            h("button", { onclick: () => run(() => removeCard(c.name)) }, "Delete")))))),
    h("div", { class: "section-heading" },
      h("h3", {}, edit ? `Edit ${edit.config["Card Name"]}` : "Add a card"),
      h("p", { class: "hint" }, "Use a sample CSV to match your bank's columns to the details below.")),
    cardForm(edit, savedSample),
  );
}

async function removeCard(name) {
  if (!confirm(`Delete the card "${name}"? Statements already imported are not affected.`)) return;
  await api("DELETE", `/api/configs/${encodeURIComponent(name)}`);
  show(`Deleted ${name}.`);
  await navigate("/cards", { replace: true, preserveMessage: true });
}

function cardForm(edit, savedSample = null) {
  const current = edit ? edit.config : { "Card Name": "", Columns: {}, "Date Format": "%m/%d/%Y", "Negate Amount": false };
  let sample = null;
  let sampleLoad = 0;
  let previewRequest = 0;
  let source = null;
  const name = h("input", { type: "text", value: edit && edit.name, placeholder: "Defaults to Card name" });
  const card = h("input", { type: "text", value: current["Card Name"], placeholder: "e.g. Chase Sapphire", required: true });
  const file = h("input", { type: "file", accept: ".csv,text/csv" });
  const selects = Object.fromEntries(FIELDS.map(([field]) => [field, h("select", { required: true })]));
  const dateFormat = h("select", {}, DATE_FORMATS.map(([value, example]) => h("option", { value }, example)));
  if (!DATE_FORMATS.some(([value]) => value === current["Date Format"])) {
    dateFormat.append(h("option", { value: current["Date Format"] }, current["Date Format"]));
  }
  dateFormat.value = current["Date Format"];
  const preview = h("div", { class: "converted-preview" });
  const reference = h("div", { class: "source-preview" },
    h("p", { class: "empty-state" }, "Choose a statement file to see its first five rows here."));

  function setSampleReady(ready) {
    mappingSection.hidden = actions.hidden = !ready;
    for (const input of [dateFormat, ...Object.values(selects), saveButton]) input.disabled = !ready;
  }

  function showReference() {
    if (!source) return;
    if (!Array.isArray(source.source_rows)) {
      throw new Error("The server is running an older preview API. Restart ItemizeIt and open the new browser link.");
    }
    reference.replaceChildren(
      h("div", { class: "section-heading" },
        h("h3", {}, "Original statement"),
        h("p", { class: "hint" }, "First 5 data rows, unchanged from your CSV. Colors match the fields below; shared date columns use purchase-date purple.")),
      source.source_rows.length ? previewTable(source.headers, source.source_rows,
        Object.fromEntries(FIELDS.map(([field]) => [field, selects[field].value]))) :
        h("p", { class: "empty-state" }, "This file has no data rows."));
  }

  function fill(headers) {
    for (const [field] of FIELDS) {
      const chosen = selects[field].value || current.Columns[field] || "";
      const options = [...new Set([chosen, ...headers].filter(Boolean))];
      selects[field].replaceChildren(h("option", { value: "" }, "Choose a column"), ...options.map((o) => h("option", { value: o }, o)));
      selects[field].value = chosen;
    }
  }

  function config() {
    return {
      "Card Name": card.value,
      Columns: Object.fromEntries(FIELDS.map(([field]) => [field, selects[field].value])),
      "Date Format": dateFormat.value,
      "Negate Amount": current["Negate Amount"],
    };
  }

  async function refresh() {
    const request = ++previewRequest;
    if (sample === null) return;
    showReference();
    const complete = card.value.trim() && FIELDS.every(([field]) => selects[field].value);
    const result = await api("POST", "/api/configs/preview", { text: sample, config: complete ? config() : null });
    if (request !== previewRequest) return;
    source = result;
    showReference();
    if (!complete) {
      preview.replaceChildren(h("p", { class: "hint" }, "Enter a card name and choose each column to preview the converted values."));
    } else if (result.error) {
      preview.replaceChildren(h("p", { class: "error" }, result.error));
    } else {
      preview.replaceChildren(
        h("div", { class: "section-heading" }, h("h3", {}, "Converted preview"),
          h("p", { class: "hint" }, "How these rows will look when imported.")),
        previewTable(FIELDS.map(([, label]) => label), result.rows, Object.fromEntries(FIELDS)));
    }
  }

  // Shows a sample statement (a chosen file or the one saved with the card) and its mappings.
  async function useSample(read) {
    const load = ++sampleLoad;
    ++previewRequest;
    sample = null;
    source = null;
    setSampleReady(false);
    preview.replaceChildren();
    reference.replaceChildren(h("p", { class: "empty-state" }, "Reading statement..."));
    try {
      const contents = await read();
      if (load !== sampleLoad) return;
      const result = await api("POST", "/api/configs/preview", { text: contents });
      if (load !== sampleLoad) return;
      sample = contents;
      source = result;
      fill(result.headers);
      await refresh();
      if (load === sampleLoad) setSampleReady(result.headers.length > 0);
    } catch (error) {
      if (load !== sampleLoad) return;
      sample = null;
      source = null;
      reference.replaceChildren(h("p", { class: "error", role: "alert" }, `Could not read statement. ${error.message}`));
    }
  }

  file.addEventListener("change", () => {
    const selected = file.files[0];
    show("");
    if (selected) useSample(() => selected.text());
    else if (savedSample !== null) useSample(async () => savedSample);
    else {
      ++sampleLoad;
      ++previewRequest;
      sample = null;
      source = null;
      setSampleReady(false);
      preview.replaceChildren();
      reference.replaceChildren(h("p", { class: "empty-state" }, "Choose a statement file to see its first five rows here."));
    }
  });
  for (const input of [card, dateFormat, ...Object.values(selects)]) {
    input.addEventListener("change", () => run(refresh));
  }
  fill([]);

  const mappingSection = h("section", { class: "setup-section" },
    h("h3", {}, "Match your columns"),
    h("p", { class: "hint" }, "Use the original statement above to identify each field."),
    h("div", { class: "form-grid column-mappings" }, FIELDS.map(([field, label]) =>
      h("label", { class: `mapping-field mapping-${field}` }, h("span", { class: "mapping-label" }, label), selects[field]))),
    h("div", { class: "form-grid format-options" },
      h("label", {}, "Dates look like", dateFormat)),
    h("p", { class: "hint" }, "Empty and negative source amounts are excluded."),
    preview);
  const saveButton = h("button", { type: "submit", class: "primary" }, "Save card");
  const actions = h("div", { class: "form-actions" }, saveButton,
    edit && h("button", { type: "button", onclick: () => run(() => navigate("/cards")) }, "Cancel"));
  setSampleReady(false);
  if (savedSample !== null) useSample(async () => savedSample);

  return h("form", { class: "card-setup", onsubmit: (e) => { e.preventDefault(); run(async () => {
    if (saveButton.disabled) return;
    await api("PUT", `/api/configs/${encodeURIComponent(name.value.trim() || card.value.trim())}`,
      { config: config(), sample });
    show(`Saved ${card.value.trim()}.`);
    await navigate("/cards", { replace: true, preserveMessage: true });
  }); } },
    h("section", { class: "setup-section" },
      h("h3", {}, "Card details"),
      h("div", { class: "form-grid" },
        h("label", {}, "Card name (shown in your export)", card),
        h("label", {}, "Short name (optional)", name))),
    h("section", { class: "setup-section" },
      h("h3", {}, "Sample statement"),
      h("label", { class: "sample-upload" }, "Choose a CSV from this card", file),
      savedSample !== null && h("p", { class: "hint saved-sample" },
        "Showing the sample saved with this card. Choose another CSV to replace it."),
      reference),
    mappingSection, actions,
  );
}

const brand = document.querySelector(".brand");

async function quit() {
  await api("POST", "/api/quit");
  review = null;
  brand.removeAttribute("href");
  document.querySelector("nav").remove();
  document.getElementById("quit").remove();
  show("");
  render(h("h2", {}, "ItemizeIt has stopped."), h("p", {}, "You can close this tab."));
}

brand.addEventListener("click", (event) => {
  if (!brand.hasAttribute("href")) return;
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  run(() => navigate("/statements"));
});
for (const button of document.querySelectorAll("nav [data-page]")) {
  button.addEventListener("click", () => run(() => navigate(`/${button.dataset.page}`)));
}
document.getElementById("quit").addEventListener("click", () => run(quit));
window.addEventListener("popstate", () => { if (token) run(renderRoute); });

if (token) {
  if (location.pathname === "/") history.replaceState(null, "", "/statements");
  run(renderRoute);
} else {
  render(h("p", {}, "Open ItemizeIt using the link it printed when it started."));
}

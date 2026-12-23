"use strict";
const $ = (s) => document.querySelector(s),
  board = $("#board"),
  dialog = $("dialog");
const paths = {
  Reports: "M3 3v18h18M8 16v-5M13 16V5M18 16V8",
  Print: "M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6z",
  Orders: "M4 7h16l1 14H3L4 7ZM8 9V6a4 4 0 0 1 8 0v3",
  Schedule: "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M8 14h2m4 0h2m-8 3h2",
  Customers:
    "M15 21v-2a6 5 0 0 0-12 0v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M16 4q6 3 0 7m2 4q4 1 3 6",
  Catalogue:
    "M12 12C-1 10 7 -2 12 6c6 -8 13 4 0 6C9 -1 -3 7 6 12c-9 5 3 13 6 0 13 2 5 14 0 6-5 8-13-4 0-6 3 13 15 5 6 0 9-5-3-13-6 0",
  Search: "M18 10a7.5 7.5 0 1 0-15 0 7.5 7.5 0 0 0 15 0ZM16 16l5 5",
  Plus: "M5 12h14M12 5v14",
  Download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  Filter: "M3 7h6m4 0h8M3 17h10m4 0h4M9 5h4v4H9zM13 15h4v4h-4z",
  Truck:
    "M3 17V6h12v11H9M15 10h4l3 4v3h-2M9 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0m11 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0",
  Shop: "M4 10v11h16V10M3 10l2-7h14l2 7q-3 4-6 0-3 4-6 0-3 4-6 0ZM9 21v-6h6v6",
  Right: "m9 5 7 7-7 7",
  Left: "m15 5-7 7 7 7",
  Down: "m5 9 7 7 7-7",
  Close: "M6 6l12 12M18 6 6 18",
  Edit: "M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4",
  Copy: "M9 9h11v12H9zM15 6V3H4v12h2",
  Clock: "M21 12a9 9 0 1 0-18 0 9 9 0 0 0 18 0 M12 7v5l3 2",
};
const icon = (name) =>
  '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="' +
  paths[name] +
  '"/></svg>';
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const button = (a, t, cls = "", extra = "") =>
  '<button type="button" class="' +
  cls +
  '" data-do="' +
  a +
  '" ' +
  extra +
  ">" +
  t +
  "</button>";
const round = (a, i, label) =>
  button(
    a,
    icon(i),
    "plain square",
    'aria-label="' + label + '" title="' + label + '"',
  );
const money = (n) =>
  "S$" +
  (n / 100).toLocaleString("en-SG", {
    minimumFractionDigits: n % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  });
const format = (d, o = { day: "numeric", month: "short" }) =>
  new Date(d + "T12:00:00").toLocaleDateString("en-GB", o);
const shift = (day, n) =>
  new Date(Date.parse(day) + n * 86400000).toISOString().slice(0, 10);
const number = (p) => "+65 " + p.slice(0, 4) + " " + p.slice(4);
const sum = (list, key = "total") => list.reduce((s, o) => s + o[key], 0);
const views = ["Orders", "Schedule", "Customers", "Catalogue", "Reports"];
const clean = () => ({ date: "", method: "", paid: "", sort: "Newest" });
let db,
  c,
  today,
  orders,
  pickup,
  flowers,
  images,
  view = location.hash === "#reports" ? "Reports" : "Orders",
  day,
  week,
  stage = "",
  query = "",
  page = 0,
  filters = clean(),
  busy = false,
  timer,
  quoteId = 0;
const limit = 8;
const delivery = (o) => o.zone !== pickup;
const method = (o) => (delivery(o) ? "Delivery" : "Pickup");
const when = (o) =>
  (o.day === today
    ? "Today"
    : o.day === shift(today, 1)
      ? "Tomorrow"
      : format(o.day)) +
  " · " +
  o.slot;
const match = (...parts) =>
  parts.join(" ").toLowerCase().includes(query.trim().toLowerCase());
const get = (id) => orders.find((o) => o.id === Number(id));
const thumb = (o) => '<span class="thumb">' + images[o.bouquet] + "</span>";
const product = (o) =>
  '<span class="inline">' +
  thumb(o) +
  "<span>" +
  esc(o.bouquet) +
  "<small>" +
  o.size +
  " × " +
  o.qty +
  "</small></span></span>";
const badge = (o) =>
  '<span class="pill ' + o.stage + '">' + o.stage + "</span>";
const payment = (o) =>
  '<span class="payment ' +
  (o.paid ? "paid" : "due") +
  '">' +
  (o.paid ? "Paid" : "Unpaid") +
  "</span>";
const empty = (t = "No matching orders") =>
  '<div class="empty">' +
  icon("Catalogue") +
  "<h3>" +
  t +
  "</h3>" +
  button("clear", "Clear search & filters") +
  "</div>";
function toast(text) {
  let t = $("#toast");
  t.textContent = text;
  t.className = "on";
  clearTimeout(timer);
  timer = setTimeout(() => (t.className = ""), 3600);
}
async function api(path = "", method = "GET", data) {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "X-Posy": "studio", "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const body = await r.json();
  if (!r.ok) throw new Error(body.error || "Please try again.");
  return body;
}
function reset() {
  query = "";
  stage = "";
  filters = clean();
  page = 0;
}
function metrics() {
  let list = orders.filter((o) => o.day === today),
    hour = Number(db.clock.slice(11, 13));
  let kpi = (value, label) =>
    "<div><b>" + value + "</b><span>" + label + "</span></div>";
  $("#hero").innerHTML =
    '<div class="garden">' +
    art.hero() +
    '</div><div class="greeting"><span class="date">' +
    icon("Schedule") +
    format(today, {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    }) +
    "</span><h1>Good " +
    (hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening") +
    ', June</h1><div class="stats">' +
    kpi(list.length, "Orders today") +
    kpi(
      list.filter((o) => ["New", "Preparing"].includes(o.stage)).length,
      "To prepare",
    ) +
    kpi(list.filter((o) => o.stage === "Ready").length, "Ready") +
    kpi(money(sum(list)), "Order value") +
    "</div></div>";
}
function render() {
  document.title = view + " · Posy";
  $("nav").innerHTML = views
    .map((v) =>
      button(
        "nav:" + v,
        icon(v) + v,
        "plain " + (v === view ? "active" : ""),
        v === view ? 'aria-current="page"' : "",
      ),
    )
    .join("");
  $("#hero").hidden = view !== "Orders";
  if (view === "Reports") return reports();
  if (view === "Orders") metrics();
  $("#top").innerHTML =
    "<h2>" +
    view +
    '</h2><div class="actions">' +
    (view === "Orders" ? button("csv", icon("Download") + "Export CSV") : "") +
    button("new", icon("Plus") + "New order", "primary") +
    "</div>";
  const search =
    '<label class="search">' +
    icon("Search") +
    '<input id="search" type="search" aria-label="Search ' +
    view +
    '" placeholder="Search ' +
    view.toLowerCase() +
    '…" value="' +
    esc(query) +
    '"></label>';
  if (view === "Orders") {
    let count = Object.keys(filters).filter(
      (k) => filters[k] !== clean()[k],
    ).length;
    board.innerHTML =
      '<div class="paper"><div class="tools"><div id="tabs"></div><div class="actions">' +
      search +
      button(
        "filter",
        icon("Filter") + "Filters" + (count ? " (" + count + ")" : ""),
        count ? "selected" : "",
      ) +
      '</div></div><div id="results"></div></div>';
  } else if (view === "Schedule") {
    return schedule();
  } else
    board.innerHTML =
      '<div class="toolrow">' + search + '</div><div id="results"></div>';
  $("#search").oninput = (e) => {
    query = e.target.value;
    page = 0;
    results();
  };
  results();
}
function filtered() {
  let f = filters;
  let list = orders.filter(
    (o) =>
      match(
        "#" + o.id,
        o.phone,
        number(o.phone),
        o.name,
        o.bouquet,
        o.recipient,
        o.address,
        o.zone,
      ) &&
      (!f.method || method(o) === f.method) &&
      (!f.paid || o.paid === (f.paid === "Paid")) &&
      (!f.date || f.date === o.day),
  );
  if (f.sort === "Fulfilment")
    list.sort(
      (a, b) =>
        a.day.localeCompare(b.day) ||
        c.slots.indexOf(a.slot) - c.slots.indexOf(b.slot),
    );
  if (f.sort === "Highest total") list.sort((a, b) => b.total - a.total);
  return list;
}
const current = () => filtered().filter((o) => !stage || stage === o.stage);
function row(o) {
  return (
    '<tr data-do="show:' +
    o.id +
    '"><td>' +
    button("show:" + o.id, "#" + o.id, "plain id") +
    "</td><td>" +
    esc(o.name) +
    "<small>" +
    number(o.phone) +
    "</small></td><td>" +
    product(o) +
    '</td><td><span class="via">' +
    icon(delivery(o) ? "Truck" : "Shop") +
    method(o) +
    "</span><small>" +
    when(o) +
    '</small></td><td class="price">' +
    money(o.total) +
    "</td><td>" +
    payment(o) +
    '</td><td><label class="pill ' +
    o.stage +
    '">' +
    o.stage +
    icon("Down") +
    '<select data-stage="' +
    o.id +
    '" aria-label="Status of order ' +
    o.id +
    '">' +
    options(c.stages, o.stage) +
    "</select></label></td><td>" +
    icon("Right") +
    "</td></tr>"
  );
}
function results() {
  let target = $("#results");
  if (view === "Customers") return customers(target);
  if (view === "Catalogue") return catalogue(target);
  let all = filtered(),
    list = current();
  $("#tabs").innerHTML = ["", ...c.stages]
    .map((s) =>
      button(
        "tab:" + s,
        (s || "All orders") +
          "<em>" +
          all.filter((o) => !s || o.stage === s).length +
          "</em>",
        "plain " + (s === stage ? "chosen" : ""),
      ),
    )
    .join("");
  if (!list.length) {
    target.innerHTML = empty();
    return;
  }
  page = Math.min(page, Math.floor((list.length - 1) / limit));
  let start = page * limit;
  target.innerHTML =
    "<table><thead><tr>" +
    [
      "Order",
      "Customer",
      "Arrangement",
      "Fulfilment",
      "Total",
      "Payment",
      "Status",
      "",
    ]
      .map((t) => "<th>" + t + "</th>")
      .join("") +
    "</tr></thead><tbody>" +
    list
      .slice(start, start + limit)
      .map(row)
      .join("") +
    '</tbody></table><div class="pager"><span>Showing ' +
    (start + 1) +
    "–" +
    Math.min(start + limit, list.length) +
    " of " +
    list.length +
    ' orders</span><div class="actions">' +
    button(
      "prev",
      icon("Left"),
      "square",
      'aria-label="Previous page" ' + (!page ? "disabled" : ""),
    ) +
    "<span>Page " +
    (page + 1) +
    " of " +
    Math.ceil(list.length / limit) +
    "</span>" +
    button(
      "next",
      icon("Right"),
      "square",
      'aria-label="Next page" ' +
        (start + limit >= list.length ? "disabled" : ""),
    ) +
    "</div></div>";
}
function catalogue(target) {
  let items = flowers.filter((f) => match(f, c.flowers[f]));
  target.innerHTML = items.length
    ? '<div class="tiles">' +
      items
        .map(
          (f) =>
            '<article class="paper">' +
            images[f] +
            "<div><h3>" +
            esc(f) +
            "</h3><p>" +
            esc(c.flowers[f]) +
            '</p><div class="spread"><b>From ' +
            money(db.prices[f]) +
            "</b>" +
            button("bunch:" + flowers.indexOf(f), icon("Plus") + "Order") +
            "</div></div></article>",
        )
        .join("") +
      "</div>"
    : empty("No arrangements found");
}
function people() {
  let groups = new Map();
  for (let o of orders) {
    if (!groups.has(o.phone)) groups.set(o.phone, []);
    groups.get(o.phone).push(o);
  }
  return [...groups.values()].sort((a, b) =>
    a[0].name.localeCompare(b[0].name),
  );
}
function customers(target) {
  const groups = people().filter((g) =>
    g.some((o) => match(o.name, o.phone, number(o.phone))),
  );
  target.innerHTML = groups.length
    ? '<div class="paper">' +
      groups
        .map((g) => {
          let o = g[0];
          return button(
            "person:" + o.phone,
            '<span class="initial">' +
              esc(o.name[0]) +
              "</span><span>" +
              esc(o.name) +
              "<small>" +
              number(o.phone) +
              "</small></span><span>" +
              g.length +
              " order" +
              (g.length === 1 ? "" : "s") +
              "</span><b>" +
              money(sum(g)) +
              "</b>" +
              icon("Right"),
            "plain person",
          );
        })
        .join("") +
      "</div>"
    : empty("No customers found");
}
const mini = (o) =>
  button(
    "show:" + o.id,
    thumb(o) +
      "<span>#" +
      o.id +
      " · " +
      esc(o.name) +
      "<small>" +
      esc(o.bouquet) +
      " × " +
      o.qty +
      " · " +
      (view === "Schedule" ? method(o) : when(o)) +
      "</small></span>" +
      badge(o) +
      icon("Right"),
    "plain mini",
  );
function historyOf(phone) {
  const list = orders.filter((o) => o.phone === phone);
  panel(
    esc(list[0].name),
    "<p>" +
      number(phone) +
      "</p><h3>Order history</h3><p>" +
      money(sum(list)) +
      " total · " +
      money(sum(list.filter((o) => !o.paid))) +
      " outstanding</p>" +
      list.map(mini).join(""),
    button("client:" + phone, icon("Plus") + "New order", "primary"),
  );
}
let reportTab = location.hash === "#reports" ? "Dispatch" : "Preparation",
  dimension = "bouquet",
  requestNo = 0;
const reportNames = ["Preparation", "Dispatch", "Sales"];
const dimensions = {
  bouquet: "Arrangement",
  zone: "Zone",
  occasion: "Occasion",
  size: "Size",
};
const reportOrder = (id) => button("show:" + id, "#" + id, "plain ticket");
function reportTable(labels, rows) {
  return (
    '<div class="sheetTable"><table><thead><tr>' +
    labels.map((t) => "<th>" + esc(t) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (cells) =>
          "<tr>" +
          cells.map((cell) => "<td>" + cell + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function prepView(rows) {
  const totals = [
    ["Bouquets to prepare", sum(rows, "pieces")],
    ["Estimated stems", sum(rows, "stems")],
    ["Wrapping sheets", sum(rows, "sheets")],
    ["Ribbon", sum(rows, "ribbon_cm") / 100 + " m"],
  ];
  const grid = rows
    .map(
      (batch) =>
        '<section class="batch"><div class="spread"><h3>' +
        batch.size +
        '</h3><span class="pill Completed">' +
        batch.pieces +
        " pcs</span></div><p>" +
        batch.stems +
        " stems · " +
        batch.sheets +
        " sheets · " +
        batch.ribbon_cm / 100 +
        " m ribbon</p>" +
        (batch.recipes
          .map(
            (item) =>
              '<div class="recipe"><div class="inline">' +
              thumb(item) +
              "<div><b>" +
              esc(item.bouquet) +
              " × " +
              item.pieces +
              "</b><small>" +
              item.in_progress +
              " preparing · " +
              item.cards +
              ' cards</small></div></div><div class="refs">' +
              item.orders.map(reportOrder).join("") +
              "</div></div>",
          )
          .join("") || '<p class="idle">No outstanding work</p>') +
        "</section>",
    )
    .join("");
  return [
    totals,
    "New and preparing orders only. Supply estimates include work in progress.",
    '<div class="batches">' + grid + "</div>",
  ];
}
function dispatchView(windows) {
  const stops = windows.flatMap((w) => w.stops);
  const totals = [
    ["Delivery stops", stops.length],
    ["Ready for courier", sum(windows, "ready")],
    ["Bouquets", sum(stops, "pieces")],
    ["Balance to collect", money(sum(windows, "outstanding"))],
  ];
  const schedule = windows
    .map(
      (w) =>
        '<div class="shift"><div class="spread"><h3>' +
        esc(w.slot) +
        "</h3><span>" +
        w.ready +
        " of " +
        w.stops.length +
        " ready · " +
        money(w.outstanding) +
        " due</span></div>" +
        (w.stops.length
          ? reportTable(
              [
                "Order",
                "Recipient",
                "Address",
                "Zone",
                "Bouquets",
                "Status",
                "Balance",
              ],
              w.stops.map((s) => [
                reportOrder(s.order),
                esc(s.recipient),
                esc(s.address),
                esc(s.zone),
                s.pieces,
                badge({ stage: s.status }),
                money(s.payable),
              ]),
            )
          : "<small>No deliveries scheduled</small>") +
        "</div>",
    )
    .join("");
  return [
    totals,
    "Open deliveries by time slot, sorted by zone and address. Pickup and completed orders are excluded.",
    schedule,
  ];
}
function salesView(sales) {
  const rows = sales[dimension];
  const totals = [
    ["Orders", sum(rows, "orders")],
    ["Order value", money(sum(rows))],
    ["Paid", money(sum(rows, "paid"))],
    ["Outstanding", money(sum(rows, "due"))],
  ];
  const menu =
    '<div class="spread breakdown"><h3>Sales breakdown</h3><label>Group by <select id="group">' +
    options(Object.keys(dimensions), dimension, (k) => dimensions[k]) +
    "</select></label></div>";
  const grid = reportTable(
    [
      dimensions[dimension],
      "Orders",
      "Units",
      "Flowers",
      "Discount",
      "Delivery",
      "Paid",
      "Unpaid",
      "Average",
      "Total",
    ],
    rows.map((r) => [
      esc(r.label),
      r.orders,
      r.units,
      money(r.goods),
      money(r.discount),
      money(r.fees),
      money(r.paid),
      money(r.due),
      money(r.average),
      "<b>" + money(r.total) + "</b>",
    ]),
  );
  return [
    totals,
    "Orders by fulfilment date, including unpaid orders. Average is the total value per order.",
    menu + (rows.length ? grid : '<p class="idle">No orders for this date</p>'),
  ];
}
async function reports() {
  const currentRequest = ++requestNo;
  const controls =
    round("priorDate", "Left", "Previous day") +
    '<input id="reportDate" type="date" aria-label="Fulfilment date" min="2000-01-01" max="2100-12-31" value="' +
    day +
    '">' +
    round("afterDate", "Right", "Next day") +
    button("today", "Today");
  $("#top").innerHTML =
    '<h2>Studio reports</h2><div class="actions">' +
    controls +
    button("print", icon("Print") + "Print", "primary", "disabled") +
    "</div>";
  board.innerHTML =
    '<div class="paper reports"><div class="spread reportHead"><div class="actions">' +
    reportNames
      .map((name) =>
        button(
          "report:" + name,
          name,
          reportTab === name ? "active plain" : "plain",
        ),
      )
      .join("") +
    "</div><strong>" +
    format(day, {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
    }) +
    '</strong></div><div id="sheet">Loading orders…</div></div>';
  const dateInput = $("#reportDate");
  dateInput.onchange = () => {
    if (dateInput.value && dateInput.validity.valid) {
      day = week = dateInput.value;
      reports();
    }
  };
  const sheet = $("#sheet");
  try {
    const data = await api("reports/" + day);
    if (view !== "Reports" || currentRequest !== requestNo) return;
    const display = () => {
      const draw = {
        Preparation: () => prepView(data.prep),
        Dispatch: () => dispatchView(data.dispatch),
        Sales: () => salesView(data.sales),
      };
      const [totals, note, content] = draw[reportTab]();
      sheet.innerHTML =
        '<div class="totals">' +
        totals
          .map(
            ([label, n]) =>
              "<div><small>" +
              label +
              "</small><strong>" +
              n +
              "</strong></div>",
          )
          .join("") +
        "</div><p>" +
        note +
        "</p>" +
        content;
      if ($("#group"))
        $("#group").onchange = (e) => {
          dimension = e.target.value;
          display();
        };
    };
    display();
    $('[data-do="print"]').disabled = false;
  } catch (e) {
    sheet.textContent = "Could not load the report. " + e.message;
  }
}
function schedule() {
  let list = orders.filter((o) => o.day === day);
  board.innerHTML =
    '<div class="paper agenda"><div class="spread"><h3>' +
    format(day, { month: "long", year: "numeric" }) +
    '</h3><div class="actions">' +
    button("today", "Today") +
    round("back", "Left", "Previous week") +
    round("forward", "Right", "Next week") +
    '</div></div><div class="week">' +
    Array.from({ length: 7 }, (_, i) => {
      let d = shift(week, i),
        n = orders.filter((o) => o.day === d).length;
      return button(
        "day:" + d,
        format(d, { weekday: "short" }) +
          "<b>" +
          Number(d.slice(8)) +
          "</b><small>" +
          n +
          "<span> order" +
          (n === 1 ? "" : "s") +
          "</span></small>",
        d === day ? "primary" : "plain",
      );
    }).join("") +
    "</div>" +
    c.slots
      .map(
        (slot) =>
          '<div class="slot"><strong>' +
          icon("Clock") +
          slot +
          "</strong><div>" +
          (list
            .filter((o) => o.slot === slot)
            .map(mini)
            .join("") ||
            button(
              "slot:" + c.slots.indexOf(slot),
              icon("Plus") + "Add order",
              "plain",
            )) +
          "</div></div>",
      )
      .join("") +
    "</div>";
}
function exportCsv() {
  let list = current();
  if (!list.length) return toast("No matching orders to export");
  const cell = (s) =>
    '"' +
    (/^\s*[=+@-]/.test(String(s)) ? "'" : "") +
    String(s).replaceAll('"', '""') +
    '"';
  const fields = [
    "id",
    "name",
    "phone",
    "bouquet",
    "size",
    "qty",
    "occasion",
    "day",
    "slot",
    "zone",
    "recipient",
    "address",
    "code",
    "goods",
    "discount",
    "shipping",
    "total",
    "paid",
    "stage",
  ];
  const csv = [
    fields.map((k) =>
      ["goods", "discount", "shipping", "total"].includes(k) ? k + "_SGD" : k,
    ),
    ...list.map((o) =>
      fields.map((k) =>
        ["goods", "discount", "shipping", "total"].includes(k)
          ? (o[k] / 100).toFixed(2)
          : o[k],
      ),
    ),
  ]
    .map((r) => r.map(cell).join(","))
    .join("\r\n");
  let a = document.createElement("a");
  a.download = "posy-" + today + ".csv";
  a.href = URL.createObjectURL(
    new Blob(["\uFEFF" + csv], { type: "text/csv" }),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function panel(title, body, actions, form = false) {
  quoteId++;
  dialog.innerHTML =
    '<div class="drawer"><div class="spread"><h2 id="title">' +
    title +
    "</h2>" +
    round("close", "Close", "Close") +
    '</div><div class="content">' +
    (form ? '<form id="form">' + body + "</form>" : body) +
    '</div><div id="error" role="alert"></div><footer>' +
    actions +
    "</footer></div>";
  if (!dialog.open) dialog.showModal();
  dialog.querySelector("button").focus();
}
const submit = (t) =>
  '<button form="form" class="primary" type="submit">' + t + "</button>";
const pair = (a, b) =>
  '<div class="spread"><span>' + a + "</span><b>" + b + "</b></div>";
function receipt(o) {
  return (
    '<div class="receipt">' +
    pair("Flowers", money(o.goods)) +
    pair("Discount" + (o.code ? " · " + o.code : ""), "−" + money(o.discount)) +
    pair("Delivery fee", money(o.shipping)) +
    pair("Total", money(o.total)) +
    "</div>"
  );
}
function detail(o) {
  let next = c.stages[c.stages.indexOf(o.stage) + 1];
  panel(
    "Order #" + o.id,
    '<div class="spread">' +
      badge(o) +
      payment(o) +
      '</div><div class="summary">' +
      product(o) +
      button("copy:" + o.id, icon("Copy") + "Duplicate") +
      "</div><h4>Customer</h4>" +
      esc(o.name) +
      " · " +
      number(o.phone) +
      "<h4>" +
      method(o) +
      " · " +
      format(o.day, {
        weekday: "short",
        day: "numeric",
        month: "short",
        year: "numeric",
      }) +
      "</h4>" +
      o.slot +
      " · " +
      o.zone +
      (delivery(o)
        ? "<p>" + esc(o.recipient) + "<br>" + esc(o.address) + "</p>"
        : "") +
      "<h4>" +
      o.occasion +
      "</h4><blockquote>" +
      esc(o.card || "No card message") +
      "</blockquote>" +
      (o.note ? "<h4>Studio notes</h4><p>" + esc(o.note) + "</p>" : "") +
      receipt(o) +
      '<div class="spread">' +
      button("remove:" + o.id, "Delete order", "plain danger") +
      button("paid:" + o.id, "Mark as " + (o.paid ? "unpaid" : "paid")) +
      "</div>",
    button("edit:" + o.id, icon("Edit") + "Edit order", next ? "" : "primary") +
      (next ? button("advance:" + o.id, "Mark " + next, "primary") : ""),
  );
}
const options = (arr, sel, label = (x) => x) =>
  arr
    .map(
      (x) =>
        '<option value="' +
        esc(x) +
        '" ' +
        (x === sel ? "selected" : "") +
        ">" +
        esc(label(x)) +
        "</option>",
    )
    .join("");
const select = (key, label, arr, sel, fn) =>
  "<label>" +
  label +
  '<select name="' +
  key +
  '">' +
  options(arr, sel, fn) +
  "</select></label>";
const field = (key, label, value, extra = "") =>
  "<label>" +
  label +
  '<input name="' +
  key +
  '" value="' +
  esc(value) +
  '" ' +
  extra +
  "></label>";
const duo = (a, b) => '<div class="duo">' + a + b + "</div>";
const dateField = (date, required) =>
  field(
    "date",
    "Fulfilment date",
    date,
    'type="date" min="2000-01-01" max="2100-12-31" ' +
      (required ? "required" : ""),
  );
function filterPanel() {
  panel(
    "Filter orders",
    dateField(filters.date, false) +
      select(
        "method",
        "Fulfilment",
        ["", "Delivery", "Pickup"],
        filters.method,
        (x) => x || "All methods",
      ) +
      select(
        "paid",
        "Payment",
        ["", "Paid", "Unpaid"],
        filters.paid,
        (x) => x || "All payments",
      ) +
      select(
        "sort",
        "Sort by",
        ["Newest", "Fulfilment", "Highest total"],
        filters.sort,
      ),
    button("clear", "Reset all") + submit("Apply filters"),
    true,
  );
  $("#form").onsubmit = (e) => {
    e.preventDefault();
    filters = Object.fromEntries(new FormData(e.target));
    page = 0;
    dialog.close();
    render();
  };
}
function editor(seed = {}, id = null, copy = false) {
  let o = {
    day: view === "Schedule" ? day : today,
    qty: 1,
    size: "Classic",
    zone: pickup,
    bouquet: flowers[0],
    stage: "New",
    paid: false,
    code: "",
    ...seed,
  };
  const area = (key, label, max) =>
    "<label>" +
    label +
    '<textarea rows="2" maxlength="' +
    max +
    '" name="' +
    key +
    '">' +
    esc(o[key]) +
    "</textarea></label>";
  const peopleList = people().map((g) => g[0]);
  let customer =
    field(
      "name",
      "Customer name",
      o.name,
      'maxlength="80" required list="names" placeholder="Full name"',
    ) +
    '<datalist id="names">' +
    peopleList
      .map(
        (p) =>
          '<option value="' +
          esc(p.name) +
          '">' +
          number(p.phone) +
          "</option>",
      )
      .join("") +
    "</datalist>";
  panel(
    id ? "Edit #" + id : copy ? "Duplicate order" : "New order",
    duo(
      customer,
      field(
        "phone",
        "Phone",
        o.phone,
        'type="tel" required maxlength="20" placeholder="8-digit SG number"',
      ),
    ) +
      select(
        "bouquet",
        "Arrangement",
        flowers,
        o.bouquet,
        (f) => f + " · " + money(db.prices[f]),
      ) +
      duo(
        select("size", "Size", c.sizes, o.size),
        field(
          "qty",
          "Quantity",
          o.qty,
          'type="number" min="1" max="20" required',
        ),
      ) +
      duo(
        dateField(o.day, true),
        select("slot", "Time slot", c.slots, o.slot),
      ) +
      select("zone", "Pickup or delivery", c.zones, o.zone, (z) =>
        z === pickup ? z : "Delivery · " + z + " · " + money(db.fees[z]),
      ) +
      '<div id="shipping">' +
      field("recipient", "Recipient", o.recipient, 'maxlength="80"') +
      field("address", "Delivery address", o.address, 'maxlength="220"') +
      "</div>" +
      duo(
        select("occasion", "Occasion", c.occasions, o.occasion),
        select("code", "Promo code", c.codes, o.code, (x) =>
          x ? x + " · " + db.rates[x] + "%" : "None",
        ),
      ) +
      duo(
        select("stage", "Order status", c.stages, o.stage),
        select(
          "paid",
          "Payment",
          ["Unpaid", "Paid"],
          o.paid ? "Paid" : "Unpaid",
        ),
      ) +
      '<div id="bill"></div>' +
      area("card", "Card message", 300) +
      area("note", "Studio notes", 400),
    '<strong id="live" aria-live="polite"></strong>' +
      button("close", "Cancel") +
      submit(id ? "Save changes" : "Create order"),
    true,
  );
  const form = $("#form"),
    f = form.elements;
  function draft() {
    let d = Object.fromEntries(new FormData(form));
    return {
      ...d,
      day: d.date,
      qty: Number(d.qty),
      paid: d.paid === "Paid",
      revision: id ? o.revision : undefined,
    };
  }
  async function update() {
    let token = ++quoteId,
      d = draft();
    $("#shipping").hidden = !delivery(d);
    f.recipient.required = f.address.required = delivery(d);
    $("#live").textContent = "Pricing…";
    $("#bill").innerHTML = "";
    try {
      let result = await api("quote", "POST", {
        bouquet: d.bouquet,
        qty: d.qty,
        size: d.size,
        code: d.code,
        zone: d.zone,
      });
      if (token === quoteId) {
        $("#live").textContent = money(result.total);
        $("#bill").innerHTML = receipt({ ...d, ...result });
      }
    } catch (e) {
      if (token === quoteId) $("#live").textContent = "Check quote";
    }
  }
  form.oninput = (e) => {
    if (["zone", "size", "qty", "code", "bouquet"].includes(e.target.name))
      update();
  };
  f.namedItem("name").onchange = (e) => {
    const found = peopleList.filter((p) => p.name === e.target.value);
    if (!f.phone.value && found.length === 1) f.phone.value = found[0].phone;
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    save(id, draft());
  };
  update();
}
async function save(id, data, remove = false, quick = false) {
  if (busy) return;
  busy = true;
  try {
    let record = await api(
      "orders" + (id ? "/" + id : ""),
      remove ? "DELETE" : id ? "PUT" : "POST",
      data,
    );
    if (remove) orders = orders.filter((o) => o.id !== id);
    else if (id) orders[orders.findIndex((o) => o.id === id)] = record;
    else orders.unshift(record);
    if (!quick && !remove) {
      reset();
      view = "Orders";
    }
    dialog.close();
    render();
    toast(
      "Order #" +
        record.id +
        (remove ? " deleted" : id ? " updated" : " created") +
        (remove ? "" : " · " + money(record.total)),
    );
  } catch (e) {
    if (dialog.open) $("#error").textContent = e.message;
    else {
      render();
      toast(e.message);
    }
  } finally {
    busy = false;
  }
}
document.addEventListener("change", (e) => {
  if (e.target.dataset.stage) {
    let o = get(e.target.dataset.stage);
    save(o.id, { ...o, stage: e.target.value }, false, true);
  }
});
dialog.addEventListener("click", (e) => {
  if (e.target === dialog && !busy) dialog.close();
});
dialog.addEventListener("cancel", (e) => {
  if (busy) e.preventDefault();
});
document.addEventListener("click", (e) => {
  if (busy || e.target.closest("select,.pill:has(select)")) return;
  const target = e.target.closest("[data-do]");
  if (!target) return;
  let [a, k] = target.dataset.do.split(":"),
    o = get(k);
  switch (a) {
    case "report":
      reportTab = k;
      return reports();
    case "print":
      return window.print();
    case "priorDate":
    case "afterDate": {
      const nextDay = shift(day, a === "priorDate" ? -1 : 1);
      if (nextDay >= "2000-01-01" && nextDay <= "2100-12-31")
        day = week = nextDay;
      return reports();
    }
    case "nav":
      view = k;
      reset();
      break;
    case "tab":
      stage = k;
      page = 0;
      return results();
    case "clear":
      dialog.close();
      reset();
      break;
    case "prev":
    case "next":
      page += a === "prev" ? -1 : 1;
      results();
      $("#top").scrollIntoView({ block: "start" });
      return;
    case "close":
      return dialog.close();
    case "filter":
      return filterPanel();
    case "csv":
      return exportCsv();
    case "today":
      day = week = today;
      break;
    case "back":
    case "forward":
      day = week = shift(week, a === "back" ? -7 : 7);
      break;
    case "day":
      day = k;
      break;
    case "slot":
      return editor({ slot: c.slots[k] });
    case "person":
      return historyOf(k);
    case "client":
      return editor({ name: orders.find((o) => o.phone === k).name, phone: k });
    case "bunch":
      return editor({ bouquet: flowers[k] });
    case "show":
      return detail(o);
    case "new":
      return editor();
    case "edit":
      return editor(o, o.id);
    case "copy":
      return editor(
        { ...o, day: today, paid: false, stage: "New" },
        null,
        true,
      );
    case "paid":
      return save(o.id, { ...o, paid: !o.paid }, false, true);
    case "advance":
      return save(
        o.id,
        { ...o, stage: c.stages[c.stages.indexOf(o.stage) + 1] },
        false,
        true,
      );
    case "remove":
      return panel(
        "Delete #" + k + "?",
        "This permanently removes the order for " +
          esc(o.name) +
          " from your studio and customer history.",
        button("show:" + k, "Cancel") +
          button("delete:" + k, "Delete order", "red"),
      );
    case "delete":
      return save(o.id, { revision: o.revision }, true);
  }
  render();
});
async function start() {
  db = await api("orders");
  orders = db.orders;
  c = db.catalog;
  flowers = Object.keys(c.flowers);
  images = Object.fromEntries(flowers.map((f, i) => [f, art.bunch(i)]));
  today = week = day = db.clock.slice(0, 10);
  pickup = c.zones[0];
  render();
}
start().catch((e) => {
  board.textContent = "Unable to load the studio. " + e.message;
  console.error(e);
});

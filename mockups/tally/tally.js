/* Tally-style mockup — shared engine (vanilla JS): shell, demo data, ledger lookup, Accept dialog, report row navigation, Go To.
   Ye sirf mockup hai (koi server nahi). Asli build me yahi keyboard flow Jinja pages par lagega. */
(function () {
  var T = (window.T = {});

  /* ---------- Demo data (Nrupex Solder LLP, 1-Apr-2026 se 9-Dec-2026) ---------- */
  T.company = "Nrupex Solder LLP";
  T.period = "1-Apr-26 to 9-Dec-26";
  T.ledgers = [
    { n: "Cash", g: "Cash-in-hand", bal: 60000, s: "Dr" },
    { n: "HDFC Bank", g: "Bank Accounts", bal: 380000, s: "Dr" },
    { n: "Auto Components Ltd", g: "Sundry Debtors", bal: 690000, s: "Dr", st: "Gujarat" },
    { n: "Gujarat Cable Works", g: "Sundry Debtors", bal: 810000, s: "Dr", st: "Gujarat" },
    { n: "Shakti Electricals", g: "Sundry Debtors", bal: 640000, s: "Dr", st: "Maharashtra" },
    { n: "Shree Chemicals", g: "Sundry Creditors", bal: 240000, s: "Cr", st: "Gujarat" },
    { n: "Mehta Transport", g: "Sundry Creditors", bal: 120000, s: "Cr", st: "Gujarat" },
    { n: "Om Packaging", g: "Sundry Creditors", bal: 100000, s: "Cr", st: "Rajasthan" },
    { n: "Output CGST", g: "Duties & Taxes", bal: 38000, s: "Cr" },
    { n: "Output SGST", g: "Duties & Taxes", bal: 38000, s: "Cr" },
    { n: "Output IGST", g: "Duties & Taxes", bal: 34000, s: "Cr" },
    { n: "Input CGST", g: "Duties & Taxes", bal: 0, s: "Dr" },
    { n: "Input SGST", g: "Duties & Taxes", bal: 0, s: "Dr" },
    { n: "Input IGST", g: "Duties & Taxes", bal: 0, s: "Dr" },
    { n: "Sales - Soldering Wire", g: "Sales Accounts", bal: 3620000, s: "Cr" },
    { n: "Sales - Solder Bar", g: "Sales Accounts", bal: 180000, s: "Cr" },
    { n: "Purchase - Raw Material", g: "Purchase Accounts", bal: 2450000, s: "Dr" },
    { n: "Purchase - Packing Material", g: "Purchase Accounts", bal: 150000, s: "Dr" },
    { n: "Freight Inward", g: "Direct Expenses", bal: 90000, s: "Dr" },
    { n: "Power & Fuel", g: "Direct Expenses", bal: 110000, s: "Dr" },
    { n: "Wages", g: "Direct Expenses", bal: 50000, s: "Dr" },
    { n: "Rent", g: "Indirect Expenses", bal: 120000, s: "Dr" },
    { n: "Salary", g: "Indirect Expenses", bal: 140000, s: "Dr" },
    { n: "Office Expenses", g: "Indirect Expenses", bal: 45000, s: "Dr" },
    { n: "Telephone & Internet", g: "Indirect Expenses", bal: 20000, s: "Dr" },
    { n: "Bank Charges", g: "Indirect Expenses", bal: 15000, s: "Dr" },
    { n: "Capital Account - Partners", g: "Capital Account", bal: 2500000, s: "Cr" },
    { n: "Term Loan - HDFC", g: "Loans (Liability)", bal: 500000, s: "Cr" },
    { n: "Plant & Machinery", g: "Fixed Assets", bal: 1200000, s: "Dr" },
    { n: "Opening Stock", g: "Stock-in-hand", bal: 400000, s: "Dr" },
  ];
  // Closing stock inventory se aata hai (Tally jaisa: P&L me Opening Stock + Purchases - Closing Stock)
  T.closingStock = 520000;
  // Group -> upar ka section (Trial Balance / Balance Sheet / P&L ke liye)
  T.groupParent = {
    "Capital Account": "Capital Account", "Loans (Liability)": "Loans (Liability)", "Duties & Taxes": "Current Liabilities", "Sundry Creditors": "Current Liabilities",
    "Fixed Assets": "Fixed Assets", "Stock-in-hand": "Current Assets", "Sundry Debtors": "Current Assets", "Cash-in-hand": "Current Assets", "Bank Accounts": "Current Assets",
    "Sales Accounts": "Sales Accounts", "Purchase Accounts": "Purchase Accounts", "Direct Expenses": "Direct Expenses", "Indirect Expenses": "Indirect Expenses"
  };
  // Ek group ka net (Dr positive, Cr negative)
  T.groupNet = function (g) {
    return T.ledgers.filter(function (l) { return l.g === g; }).reduce(function (s, l) { return s + (l.s === "Dr" ? l.bal : -l.bal); }, 0);
  };
  T.groupsIn = function (parent) { return Object.keys(T.groupParent).filter(function (g) { return T.groupParent[g] === parent; }); };
  T.parentNet = function (p) { return T.groupsIn(p).reduce(function (s, g) { return s + T.groupNet(g); }, 0); };
  T.netProfit = function () {
    var sales = -T.parentNet("Sales Accounts"), pur = T.parentNet("Purchase Accounts"), dir = T.parentNet("Direct Expenses"), ind = T.parentNet("Indirect Expenses");
    var open = T.groupNet("Stock-in-hand");
    return sales + T.closingStock - open - pur - dir - ind;
  };
  // Demo vouchers (Day Book): [date, particulars, type, no, dr, cr, cancelled]
  T.vouchers = [
    ["2026-12-09", "Auto Components Ltd", "Sales", "INV-2026-031", 295000, 0],
    ["2026-12-09", "HDFC Bank", "Receipt", "22", 250000, 0],
    ["2026-12-08", "Shree Chemicals", "Purchase", "SC/0912", 0, 141600],
    ["2026-12-08", "Shree Chemicals", "Payment", "14", 120000, 0],
    ["2026-12-07", "Gujarat Cable Works", "Sales", "INV-2026-030", 412000, 0],
    ["2026-12-07", "Mehta Transport", "Journal", "9", 0, 4500],
    ["2026-12-06", "Shakti Electricals", "Sales", "INV-2026-029", 188500, 0, 1],
    ["2026-12-05", "HDFC Bank", "Contra", "5", 50000, 0],
    ["2026-12-04", "Om Packaging", "Purchase", "OP/2231", 0, 58000],
    ["2026-12-03", "Rent", "Payment", "13", 30000, 0],
  ];
  T.vtypeKey = { Sales: "invoice.html?type=Sales&alter=1", Purchase: "invoice.html?type=Purchase&alter=1" };
  T.voucherHref = function (v) { return T.vtypeKey[v[2]] || ("voucher.html?type=" + v[2] + "&alter=1"); };
  /* Product picker data — app ke asli picker jaisa (quotation drawer): Category -> ek ek attribute (sequence me) -> final product.
     Category ke fields ka order wahi jo Product Categories master me set hai. Asli build me ye DB se aayega (hardcode nahi). */
  T.categories = [
    { name: "Soldering Wire", fields: ["Alloy Grade", "Thickness", "Flux", "Spool"] },
    { name: "Solder Bar", fields: ["Alloy Grade", "Bar Weight"] },
    { name: "Flux", fields: ["Flux Type"] },
  ];
  T.products = [];
  (function () {
    var spoolRate = { "250G": 450, "500G": 850, "1KG": 1650 }, alloyAdd = { "60/40": 0, "63/37": 70 }, fluxAdd = { "1.10%": 0, "2.00%": 20 };
    ["60/40", "63/37"].forEach(function (al) {
      ["0.8mm", "1.0mm", "1.6mm"].forEach(function (th) {
        ["1.10%", "2.00%"].forEach(function (fx) {
          ["250G", "500G", "1KG"].forEach(function (sp) {
            T.products.push({ n: "Soldering Wire " + al + " " + th + " " + fx + " " + sp, cat: "Soldering Wire", attrs: { "Alloy Grade": al, "Thickness": th, "Flux": fx, "Spool": sp },
              per: "PCS", rate: spoolRate[sp] + alloyAdd[al] * (sp === "1KG" ? 2 : sp === "500G" ? 1 : 0.5) + fluxAdd[fx] * (sp === "1KG" ? 2 : sp === "500G" ? 1 : 0.5), gst: 18 });
          });
        });
      });
      [["1KG", 520], ["5KG", 2550]].forEach(function (b) {
        T.products.push({ n: "Solder Bar " + al + " " + b[0], cat: "Solder Bar", attrs: { "Alloy Grade": al, "Bar Weight": b[0] }, per: "PCS", rate: b[1] + alloyAdd[al] * (b[0] === "5KG" ? 5 : 1), gst: 18 });
      });
    });
    [["Rosin Core", 140], ["No-Clean", 165]].forEach(function (f) {
      T.products.push({ n: "Flux " + f[0], cat: "Flux", attrs: { "Flux Type": f[0] }, per: "PCS", rate: f[1], gst: 18 });
    });
  })();
  T.productByName = function (n) { return T.products.filter(function (p) { return p.n === n; })[0]; };
  T.cash = function (l) { return l.g === "Cash-in-hand" || l.g === "Bank Accounts"; };

  /* ---------- Chhote helpers ---------- */
  T.inr = function (n, dec) {
    // Indian grouping: 12,34,567.00
    var neg = n < 0; n = Math.abs(n);
    var s = n.toFixed(dec === undefined ? 2 : dec), p = s.split("."), a = p[0], last = a.slice(-3), rest = a.slice(0, -3);
    if (rest) { rest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ","); last = rest + "," + last; } else { last = a; }
    return (neg ? "-" : "") + last + (p[1] !== undefined ? "." + p[1] : "");
  };
  T.$ = function (s, r) { return (r || document).querySelector(s); };
  T.$$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  T.esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); };
  T.param = function (k) { return new URLSearchParams(location.search).get(k); };
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"], MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  T.today = new Date(2026, 11, 9);
  T.dateStr = function (d) { return d.getDate() + "-" + MON[d.getMonth()] + "-" + String(d.getFullYear()).slice(2); };
  T.dayName = function (d) { return DAYS[d.getDay()]; };

  /* ---------- Shell: top bar + window + right buttons + bottom bar ---------- */
  var NAV = [
    ["F4", "Contra", "voucher.html?type=Contra"], ["F5", "Payment", "voucher.html?type=Payment"], ["F6", "Receipt", "voucher.html?type=Receipt"],
    ["F7", "Journal", "voucher.html?type=Journal"], ["F8", "Sales", "invoice.html?type=Sales"], ["F9", "Purchase", "invoice.html?type=Purchase"],
  ];
  T.goTo = [
    ["Gateway of Tally", "index.html"], ["Create Voucher: Payment (F5)", "voucher.html?type=Payment"], ["Create Voucher: Receipt (F6)", "voucher.html?type=Receipt"],
    ["Create Voucher: Contra (F4)", "voucher.html?type=Contra"], ["Create Voucher: Journal (F7)", "voucher.html?type=Journal"],
    ["Create Voucher: Sales (F8)", "invoice.html?type=Sales"], ["Create Voucher: Purchase (F9)", "invoice.html?type=Purchase"],
    ["Day Book", "daybook.html"], ["Trial Balance", "trial_balance.html"], ["Profit & Loss A/c", "profit_loss.html"], ["Balance Sheet", "balance_sheet.html"],
    ["Chart of Accounts", "group_summary.html?g=All"], ["Ledger: Auto Components Ltd", "ledger.html?l=Auto Components Ltd"], ["Ledger: Cash", "ledger.html?l=Cash"],
  ];

  /* opts: {title, bg ('green'|'peach'|'white'|''), side:[[key,label,href|fn]], bar:[[key,label,fn]], html} */
  T.mount = function (opts) {
    var top = '<div class="t-top"><span class="brand"><img src="nrupex_logo.png" alt="Nrupex"></span>' +
      '<button data-k="company"><span class="u">K</span>: Company</button><button data-k="data"><span class="u">Y</span>: Data</button>' +
      '<button data-k="go" id="top-go"><span class="u">G</span>: Go To</button><button data-k="imp"><span class="u">O</span>: Import</button>' +
      '<button data-k="exp"><span class="u">E</span>: Export</button><button data-k="print"><span class="u">P</span>: Print</button><span class="sp"></span>' +
      '<span class="cmp">' + T.esc(T.company) + '</span><a href="index.html">Mockup home</a></div>';
    var side = (opts.side || []).map(function (b, i) {
      if (b === "gap") return '<div class="gap"></div>';
      return '<button data-side="' + i + '"><b>' + T.esc(b[0]) + "</b>: " + T.esc(b[1]) + "</button>";
    }).join("");
    var bar = (opts.bar || []).map(function (b, i) { return '<button data-bar="' + i + '"><b>' + T.esc(b[0]) + "</b>" + (b[1] ? ": " + T.esc(b[1]) : "") + "</button>"; }).join("");
    document.body.innerHTML = top + '<div class="t-body"><div class="t-main"><div class="t-win ' + (opts.bg || "") + '"><div class="t-title"><span>' + T.esc(opts.title) +
      '</span><span class="c">' + T.esc(T.company) + '</span><span class="x" id="t-x">&times;</span></div><div class="t-content" id="t-content">' + (opts.html || "") + "</div>" +
      (bar ? '<div class="t-bar">' + bar + "</div>" : "") +
      '<div class="lookup" id="lookup"><div class="lt"></div><div class="lq"></div><ul></ul></div><div class="dlg-bg" id="dlg"><div class="dlg"><div class="dt"></div><div class="db"></div></div></div>' +
      '<div class="toast" id="toast"></div></div></div><div class="t-side">' + side + "</div></div>";
    T.$$("[data-side]").forEach(function (el) {
      var b = opts.side[+el.getAttribute("data-side")];
      el.addEventListener("click", function () { act(b[2]); });
    });
    T.$$("[data-bar]").forEach(function (el) {
      var b = opts.bar[+el.getAttribute("data-bar")];
      el.addEventListener("click", function () { if (b[2]) act(b[2]); });
    });
    T.$("#t-x").addEventListener("click", function () { T.back(T.backTo); });
    T.$("#top-go").addEventListener("click", T.openGoTo);
    T.$$(".t-top [data-k]").forEach(function (el) { if (el.getAttribute("data-k") !== "go") el.addEventListener("click", function () { T.toast("Not part of this mockup"); }); });
  };
  function act(a) { if (typeof a === "function") a(); else if (typeof a === "string") location.href = a; }
  T.sideVoucherButtons = function () {
    var s = [["F2", "Date", function () { T.toast("Date change (F2) works the same way as Tally"); }], "gap"];
    NAV.forEach(function (n) { s.push([n[0], n[1], n[2]]); });
    return s;
  };
  T.back = function (to) { if (to) location.href = to; else location.href = "index.html"; };

  /* ---------- Toast / dialog ---------- */
  var toastTimer;
  T.toast = function (msg) {
    var el = T.$("#toast"); if (!el) return; el.textContent = msg; el.className = "toast open";
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el.className = "toast"; }, 2600);
  };
  T.dialog = function (title, html, buttons) {
    var bg = T.$("#dlg"); T.$(".dt", bg).textContent = title; T.$(".db", bg).innerHTML = html; bg.classList.add("open");
    T.dlgOpen = { buttons: buttons };
    T.$$(".yn span", bg).forEach(function (sp, i) { sp.addEventListener("click", function () { buttons[i].fn(); }); });
  };
  T.closeDialog = function () { T.$("#dlg").classList.remove("open"); T.dlgOpen = null; };
  T.accept = function (what, onYes) {
    T.dialog("Accept", "<div>" + T.esc(what) + '</div><div class="yn"><span class="on">Yes</span><span>No</span></div>', [{ k: "y", fn: function () { T.closeDialog(); onYes(); } }, { k: "n", fn: T.closeDialog }]);
  };
  T.message = function (title, text) {
    T.dialog(title, "<div>" + T.esc(text) + '</div><div class="yn"><span class="on">OK</span></div>', [{ k: "o", fn: T.closeDialog }]);
  };

  /* ---------- Lookup list (ledger / item chunna) ---------- */
  var LK = (T.lookup = { open: false, items: [], idx: 0, onPick: null, input: null });
  T.lookupOpen = function (title, items, input, onPick) {
    LK.items = items; LK.onPick = onPick; LK.input = input; LK.title = title; LK.idx = 0; LK.open = true;
    T.$("#lookup").classList.add("open"); lkRender();
  };
  T.lookupClose = function () { LK.open = false; var el = T.$("#lookup"); if (el) el.classList.remove("open"); };
  function lkFiltered() {
    var q = (LK.input && LK.input.value || "").trim().toLowerCase();
    return LK.items.filter(function (it) { return !q || it.label.toLowerCase().indexOf(q) > -1; });
  }
  function lkRender() {
    var list = lkFiltered(), el = T.$("#lookup");
    if (LK.idx >= list.length) LK.idx = Math.max(0, list.length - 1);
    T.$(".lt", el).textContent = LK.title;
    T.$(".lq", el).textContent = LK.input && LK.input.value ? LK.input.value : "";
    T.$("ul", el).innerHTML = list.map(function (it, i) { return '<li data-i="' + i + '" class="' + (i === LK.idx ? "on" : "") + '"><span>' + T.esc(it.label) + "</span>" + (it.right ? "<small>" + T.esc(it.right) + "</small>" : "") + "</li>"; }).join("") ||
      '<li><span class="dim">No match</span></li>';
    T.$$("li[data-i]", el).forEach(function (li) { li.addEventListener("mousedown", function (e) { e.preventDefault(); LK.idx = +li.getAttribute("data-i"); lkPick(); }); });
    var on = T.$("li.on", el); if (on && on.scrollIntoView) on.scrollIntoView({ block: "nearest" });
  }
  function lkPick() { var list = lkFiltered(); if (!list.length) return; var it = list[LK.idx]; T.lookupClose(); if (LK.onPick) LK.onPick(it); }
  T.ledgerItems = function (filterFn) {
    return T.ledgers.filter(filterFn || function () { return true; }).map(function (l) { return { label: l.n, right: l.g, data: l }; });
  };
  /* ek input ko lookup se bandho: focus par list khulti hai, type karne par filter, Enter se pick */
  T.bindLookup = function (input, title, itemsFn, onPick) {
    var tt = function () { return typeof title === "function" ? title() : title; };
    input.addEventListener("focus", function () { T.lookupOpen(tt(), itemsFn(), input, onPick); });
    input.addEventListener("input", function () { if (!LK.open || LK.input !== input) T.lookupOpen(tt(), itemsFn(), input, onPick); LK.idx = 0; lkRender(); });
    input.addEventListener("blur", function () { setTimeout(function () { if (document.activeElement !== input && LK.input === input) T.lookupClose(); }, 120); });
  };

  /* ---------- Report row navigation (Up / Down / Enter / Esc) ---------- */
  T.reportRows = function (rows) {
    T.rows = rows; T.rowIdx = rows.length ? 0 : -1;
    function paint() { rows.forEach(function (r, i) { r.classList.toggle("sel", i === T.rowIdx); }); if (rows[T.rowIdx] && rows[T.rowIdx].scrollIntoView) rows[T.rowIdx].scrollIntoView({ block: "nearest" }); }
    rows.forEach(function (r, i) {
      r.addEventListener("click", function () { T.rowIdx = i; paint(); });
      r.addEventListener("dblclick", function () { var h = r.getAttribute("data-href"); if (h) location.href = h; });
    });
    T.paintRows = paint; paint();
  };

  /* ---------- Go To (Alt+G) ---------- */
  T.openGoTo = function () {
    var input = document.createElement("input"); input.className = "t-in"; input.style.position = "absolute"; input.style.opacity = 0; input.style.left = "-999px"; document.body.appendChild(input);
    T.lookupOpen("Go To", T.goTo.map(function (g) { return { label: g[0], data: g }; }), input, function (it) { location.href = it.data[1]; });
    input.focus(); T.goInput = input;
    input.addEventListener("input", function () { LK.idx = 0; lkRender(); });
    input.addEventListener("keydown", function (e) { lkKeys(e); });
    input.addEventListener("blur", function () { T.lookupClose(); input.remove(); T.goInput = null; });
  };
  function lkKeys(e) {
    if (e.key === "ArrowDown") { e.preventDefault(); var n = lkFiltered().length; if (n) LK.idx = (LK.idx + 1) % n; lkRender(); return true; }
    if (e.key === "ArrowUp") { e.preventDefault(); var m = lkFiltered().length; if (m) LK.idx = (LK.idx - 1 + m) % m; lkRender(); return true; }
    if (e.key === "Enter") { e.preventDefault(); lkPick(); return true; }
    if (e.key === "Escape") { e.preventDefault(); T.lookupClose(); if (T.goInput) T.goInput.blur(); return true; }
    return false;
  }

  /* ---------- Global keys ---------- */
  document.addEventListener("keydown", function (e) {
    var tag = (e.target && e.target.tagName) || "";
    // Dialog khula ho to sirf uske keys
    if (T.dlgOpen) {
      var d = T.dlgOpen, k = e.key.toLowerCase();
      e.preventDefault();
      if (k === "y" || k === "enter" || k === "o") d.buttons[0].fn();
      else if (k === "n" || k === "escape") (d.buttons[1] || d.buttons[0]).fn();
      return;
    }
    // Lookup khula ho to uske keys (input me type bhi chalta rahe)
    if (LK.open && e.target === LK.input) { if (lkKeys(e)) return; }
    if (e.altKey && (e.key === "g" || e.key === "G")) { e.preventDefault(); T.openGoTo(); return; }
    var fmap = { F4: NAV[0], F5: NAV[1], F6: NAV[2], F7: NAV[3], F8: NAV[4], F9: NAV[5] };
    if (fmap[e.key] && !e.ctrlKey && !e.altKey) { e.preventDefault(); location.href = fmap[e.key][2]; return; }
    if (e.ctrlKey && (e.key === "a" || e.key === "A") && T.onAccept) { e.preventDefault(); T.onAccept(); return; }
    if (e.ctrlKey && (e.key === "h" || e.key === "H") && T.onMode) { e.preventDefault(); T.onMode(); return; }
    if (e.key === "Escape" && (tag === "INPUT" || tag === "TEXTAREA")) { e.preventDefault(); if (T.onEscape) T.onEscape(); else T.back(T.backTo); return; }
    if (e.key === "Escape") { e.preventDefault(); T.back(T.backTo); return; }
    // Report rows
    if (T.rows && T.rows.length && tag !== "INPUT" && tag !== "TEXTAREA") {
      if (e.key === "ArrowDown") { e.preventDefault(); T.rowIdx = Math.min(T.rows.length - 1, T.rowIdx + 1); T.paintRows(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); T.rowIdx = Math.max(0, T.rowIdx - 1); T.paintRows(); }
      else if (e.key === "Enter") { var h = T.rows[T.rowIdx] && T.rows[T.rowIdx].getAttribute("data-href"); if (h) { e.preventDefault(); location.href = h; } }
      else if (e.key.toLowerCase() === "q") { T.back(T.backTo); }
    }
    if (T.onKey) T.onKey(e);
  });
})();

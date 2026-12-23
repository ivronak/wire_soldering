/* tally.js — Tally-style keyboard shell (Accounts replica, Point 14 / T2). Vanilla JS, koi library nahi (CLAUDE.md sec 2 ka user-approved apwaad).
   Kya deta hai:
     Tally.init(config)       config = {goto: [[label, url], ...], keys: {F4: url, ...}, back: url}
     Alt+G                    Go To list (type karke filter, Up / Down, Enter)
     F4 - F9                  config.keys ke hisaab se voucher screens
     Esc                      pehle khula overlay band, warna config.back (pichhla screen)
     Tally.rows(selector)     report / menu rows par Up / Down / Enter (data-href par jaata hai), 'q' = back
     Tally.lookup(...)        type-ahead list (ledger / item chunne ke liye; T4 me voucher entry yahi use karegi)
     Tally.accept / message   Accept ? (Yes / No) aur OK dialog
   Mockup (mockups/tally/tally.js) jaisa hi behaviour; yahan data server se aata hai. */
(function () {
  var T = (window.Tally = {});
  T.keys = {};
  var cfg = { goto: [], keys: {}, back: null };
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  T.esc = esc;

  /* ---------- Toast + dialog ---------- */
  var toastTimer;
  T.toast = function (msg) {
    var el = $(".toast"); if (!el) return;
    el.textContent = msg; el.className = "toast open";
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el.className = "toast"; }, 2600);
  };
  var dlg = null;
  function openDialog(title, bodyHtml, handlers) {
    var bg = $(".dlg-bg"); if (!bg) return;
    $(".dt", bg).textContent = title; $(".db", bg).innerHTML = bodyHtml; bg.classList.add("open");
    dlg = handlers;
    $$(".yn span", bg).forEach(function (sp, i) { sp.addEventListener("click", function () { (handlers[i] || handlers[0])(); }); });
  }
  function closeDialog() { var bg = $(".dlg-bg"); if (bg) bg.classList.remove("open"); dlg = null; }
  T.dialog = { open: function (title, html, handlers) { openDialog(title, html, handlers); }, close: closeDialog };      // custom dialog (bill-wise details) ke liye
  T.accept = function (what, onYes) {
    openDialog("Accept", "<div>" + esc(what) + '</div><div class="yn"><span class="on">Yes</span><span>No</span></div>', [function () { closeDialog(); onYes(); }, closeDialog]);
  };
  // Reason jaisa ek line ka text mangne wala dialog (Enter = OK, Esc = cancel)
  T.prompt = function (title, label, onOk) {
    openDialog(title, "<div>" + esc(label) + '</div><input class="t-in" id="dlg-in" autocomplete="off" />', [function () {
      var v = $("#dlg-in").value.trim();
      if (!v) return;
      closeDialog(); onOk(v);
    }, closeDialog]);
    $("#dlg-in").focus();
  };
  T.back = function () { return cfg.back; };
  T.message = function (title, text) {
    openDialog(title, "<div>" + esc(text) + '</div><div class="yn"><span class="on">OK</span></div>', [closeDialog]);
  };

  /* ---------- Lookup list ---------- */
  var LK = { open: false, items: [], idx: 0, onPick: null, input: null, title: "" };
  function filtered() {
    var q = ((LK.input && LK.input.value) || "").trim().toLowerCase();
    if (LK.title === "Go To") {       // 7.4: "gstr1", "daybook", "voucher payment" bhi mile: har shabd kahin bhi, space / dash chhod kar
      var words = q.split(/\s+/).map(squash);
      return LK.items.filter(function (it) { var s = squash(it.label); return words.every(function (w) { return s.indexOf(w) > -1; }); });
    }
    return LK.items.filter(function (it) { return !q || it.label.toLowerCase().indexOf(q) > -1; });
  }
  function squash(s) { return s.toLowerCase().replace(/[^a-z0-9]+/g, ""); }
  function render() {
    var box = $(".lookup"); if (!box) return;
    var list = filtered();
    if (LK.idx >= list.length) LK.idx = Math.max(0, list.length - 1);
    $(".lt", box).textContent = LK.title;
    $(".lq", box).textContent = (LK.input && LK.input.value) || "";
    $("ul", box).innerHTML = list.map(function (it, i) {
      return '<li data-i="' + i + '" class="' + (i === LK.idx ? "on" : "") + '"><span>' + esc(it.label) + "</span>" + (it.right ? "<small>" + esc(it.right) + "</small>" : "") + "</li>";
    }).join("") || '<li class="none">No match</li>';
    $$("li[data-i]", box).forEach(function (li) {
      li.addEventListener("mousedown", function (e) { e.preventDefault(); LK.idx = +li.getAttribute("data-i"); pick(); });
    });
    var on = $("li.on", box); if (on && on.scrollIntoView) on.scrollIntoView({ block: "nearest" });
  }
  function pick() {
    var list = filtered(); if (!list.length) return;
    var it = list[LK.idx], cb = LK.onPick; T.lookupClose(); if (cb) cb(it);
  }
  T.lookupOpen = function (title, items, input, onPick) {
    LK.items = items; LK.onPick = onPick; LK.input = input; LK.title = title; LK.idx = 0; LK.open = true; LK.moved = false;
    $(".lookup").classList.add("open"); render();
  };
  // 7.3: list me arrow se koi naam chuna hai? Tab khaali khaane par Enter "list khatam" nahi, wahi naam lena hai
  T.lookupMoved = function () { return LK.open && LK.moved; };
  // Go To khulne ke baad ledger ke naam (server se aate hain) list me jod do
  T.lookupAdd = function (items) { if (LK.open && LK.title === "Go To") { LK.items = LK.items.concat(items); render(); } };
  T.lookupClose = function () { LK.open = false; var el = $(".lookup"); if (el) el.classList.remove("open"); };
  // lookup khula ho aur focus uske input me ho to Up / Down / Enter / Esc yahan handle hote hain; true = key kha li
  function lookupKey(e) {
    var n = filtered().length;
    if (e.key === "ArrowDown") { e.preventDefault(); LK.moved = true; if (n) LK.idx = (LK.idx + 1) % n; render(); return true; }
    if (e.key === "ArrowUp") { e.preventDefault(); LK.moved = true; if (n) LK.idx = (LK.idx - 1 + n) % n; render(); return true; }
    if (e.key === "Enter") { e.preventDefault(); pick(); return true; }
    if (e.key === "Escape") {
      e.preventDefault();
      // Pick screen (data-esc-back): list khuli ho tab bhi Esc seedha peeche le jaye
      if (LK.input && LK.input.hasAttribute("data-esc-back") && cfg.back) { T.goBack(); return true; }
      T.lookupClose(); if (LK.input && LK.input.blur) LK.input.blur(); return true;
    }
    return false;
  }
  // ek input ko lookup se bandho (focus par khulta hai, type karne par filter, Enter se pick)
  T.bindLookup = function (input, title, itemsFn, onPick) {
    var tt = function () { return typeof title === "function" ? title() : title; };
    input.addEventListener("focus", function () { T.lookupOpen(tt(), itemsFn(), input, onPick); });
    input.addEventListener("input", function () { if (!LK.open || LK.input !== input) T.lookupOpen(tt(), itemsFn(), input, onPick); LK.idx = 0; render(); });
    input.addEventListener("blur", function () { setTimeout(function () { if (document.activeElement !== input && LK.input === input) T.lookupClose(); }, 120); });
  };

  /* ---------- Go To (Alt+G) ---------- */
  // Type-ahead list kisi bhi page par (Go To, voucher type filter...): items = [{label, right, data}], onPick(item)
  T.openPicker = function (title, items, onPick) {
    if (!$(".lookup")) return;
    var was = document.activeElement;       // Esc par cursor wapas wahin
    var input = document.createElement("input");
    input.style.cssText = "position:fixed;opacity:0;left:-999px;top:0";
    document.body.appendChild(input);
    T.lookupOpen(title, items, input, onPick);
    input.focus();
    input.addEventListener("input", function () { LK.idx = 0; render(); });
    // stopPropagation: warna wahi key neeche global handler me dobara chalti (Down se 2 line, Esc se list ke saath page bhi band)
    input.addEventListener("keydown", function (e) {
      if (!lookupKey(e)) return;
      e.stopPropagation();
      if (e.key === "Escape" && was && was !== document.body && document.contains(was)) was.focus();
    });
    input.addEventListener("blur", function () { if (LK.input === input) T.lookupClose(); input.remove(); });
  };
  T.openGoTo = function () {
    var was = document.activeElement;
    T.openPicker("Go To", cfg.goto.map(function (g) { return { label: g[0], right: g[2] || "", data: g }; }), function (it) { T.visit(it.data[1], was); });
    // Tally jaisa: ledger ka naam type karo to seedha uska Ledger Vouchers khule (ledger list ek baar mangwa lete hain)
    if (cfg.ledgers) {
      if (!T.ledgerItems) {
        fetch(cfg.ledgers, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : []; }).then(function (rows) {
          T.ledgerItems = rows.map(function (g) { return { label: g[0], right: g[2] || "", data: g }; });
          T.lookupAdd(T.ledgerItems);
        }).catch(function () { T.ledgerItems = null; });
      } else { T.lookupAdd(T.ledgerItems); }
    }
  };

  /* ---------- 7.4: entry ke beech Go To = purani screen band nahi hoti (TallyPrime jaisa) ----------
     Bhara hua save nahi hua (T.dirty) to chuni hui Tally screen upar ek parat (iframe) me khulti hai. Esc / X / Gateway se parat band,
     entry jaisi thi waisi. ERP ka page parat me nahi chalta, isliye wahan jaane se pehle poochte hain */
  var OVER = "tally-over";
  var inOver = window.parent !== window && window.name === OVER;      // kya ye page khud parat ke andar hai
  var overBox = null, overFrom = null;
  T.dirty = null;      // entry wali screen ye function deti hai
  function path(url) { return new URL(url, location.href).pathname; }
  T.visit = function (url, from) {
    // parat ke andar se ERP ka page: parat band karke neeche wali screen se jao (wahi bhara hua data dekh kar poochegi)
    if (inOver && !/^\/tally(\/|$)/.test(path(url))) { window.parent.postMessage({ tally: "over-visit", url: url }, location.origin); return; }
    if (!(T.dirty && T.dirty())) { location.href = url; return; }
    if (!/^\/tally(\/|$)/.test(path(url))) { T.accept("Leave this screen? Entered data will be lost.", function () { location.href = url; }); return; }
    if (overBox) return;
    overFrom = from || document.activeElement;
    overBox = document.createElement("div"); overBox.className = "t-popup";
    var frame = document.createElement("iframe"); frame.name = OVER; frame.title = "Go To";
    frame.setAttribute("data-start", path(url)); frame.src = url;
    frame.onload = function () { frame.contentWindow.focus(); };
    overBox.appendChild(frame); document.body.appendChild(overBox);
  };
  window.addEventListener("message", function (e) {
    var what = e.data && e.data.tally;
    if (!overBox || e.origin !== location.origin || (what !== "over-close" && what !== "over-visit")) return;
    overBox.remove(); overBox = null; window.focus();
    if (overFrom && overFrom !== document.body && document.contains(overFrom)) overFrom.focus();
    if (what === "over-visit") T.visit(e.data.url);
  });
  // parat me pehli screen par Esc = parat band (andar aage gaye ho to pehle wahan se peeche)
  function atOverStart() { return inOver && location.pathname === window.frameElement.getAttribute("data-start"); }
  function closeOver() { window.parent.postMessage({ tally: "over-close" }, location.origin); }

  /* ---------- 7.2: Upar ki patti (Company / Data / Import / Export / Share / Print) ---------- */
  var TOP_KEYS = { company: "alt+k", data: "alt+y", "import": "alt+o", "export": "alt+e", share: "alt+m", print: "alt+p" };
  var TOP_TITLES = { company: "Company", data: "Data", "import": "Import", "export": "Export" };
  // menu ki lines server se aati hain (permission ke hisaab se): [label, url]. url khali = Change Period (sirf jahan Alt+F2 chalta ho)
  function topItems(name) {
    var rows = (cfg.top && cfg.top[name]) || [];
    return rows.filter(function (r) { return r[1] || T.keys["alt+f2"]; }).map(function (r) { return { label: r[0], data: r }; });
  }
  // Screen ka apna shortcut (T.keys) pehle: jaise GSTR-2B par Alt+O seedha file maangta hai. Warna menu kholo. false = yahan kuch nahi
  function runTop(name) {
    var own = T.keys[TOP_KEYS[name]];
    if (own) { own(); return true; }
    var items = TOP_TITLES[name] ? topItems(name) : [];
    if (!items.length) return false;
    var was = document.activeElement;
    T.openPicker(TOP_TITLES[name], items, function (it) { if (it.data[1]) T.visit(it.data[1], was); else T.changePeriod(); });
    return true;
  }
  // Har page ke aakhir me: jo button is screen par kaam karta hai wahi chalu, baaki dhundhle
  T.paintTop = function () {
    Object.keys(TOP_KEYS).forEach(function (name) {
      var button = $("#t-" + name); if (!button) return;
      button.disabled = !(T.keys[TOP_KEYS[name]] || (TOP_TITLES[name] && topItems(name).length));
      button.addEventListener("click", function () { button.blur(); runTop(name); });
    });
  };

  // Date: "9", "9-12", "9-12-2026", "9/12/26" -> ISO (todayIso se saal / mahina bharta hai). Galat ho to null.
  T.parseDate = function (text, todayIso) {
    var NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
    var tp = todayIso.split("-").map(Number), m = String(text).trim().split(/[-\/. ]+/).filter(Boolean).map(function (tok) {
      var i = NAMES.indexOf(tok.slice(0, 3).toLowerCase());
      return isNaN(Number(tok)) && i > -1 ? i + 1 : Number(tok);          // "Dec" / "december" bhi chalta hai
    });
    if (!m.length || m.some(isNaN)) return null;
    var d = m[0], mo = m.length > 1 ? m[1] : tp[1], y = m.length > 2 ? m[2] : tp[0];
    if (y < 100) y += 2000;
    var dt = new Date(y, mo - 1, d);
    if (dt.getFullYear() !== y || dt.getMonth() !== mo - 1 || dt.getDate() !== d) return null;
    return y + "-" + String(mo).padStart(2, "0") + "-" + String(d).padStart(2, "0");
  };
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  T.showDate = function (iso) { var p = iso.split("-"); return +p[2] + "-" + MON[+p[1] - 1] + "-" + p[0]; };

  // Alt+F2 (5.2): poore Tally view ka Current Period. Gateway aur reports ise T.keys["alt+f2"] par lagate hain.
  T.changePeriod = function () {
    var p = cfg.period; if (!p) return;
    T.period(p.from, p.to, p.today, function (f, t) {
      var body = new FormData(); body.append("from", f); body.append("to", t);
      fetch(p.url, { method: "POST", body: body }).then(function (r) { return r.json(); }).then(function (res) {
        if (!res.success) { T.message("Error", res.error || "Could not change the period."); return; }
        sessionStorage.setItem("tallyPeriod", res.from + "|" + res.to);
        // is report ka apna period / mahina / saal hata do, taaki naya Current Period lage
        var u = new URL(location.href); ["from", "to", "month", "fy"].forEach(function (k) { u.searchParams.delete(k); }); location.replace(u.toString());
      }).catch(function () { T.message("Error", "Could not reach the server."); });
    }, false, "Change Current Period");
  };
  // Period badalne ke baad Esc se pichhle page par aao aur wo browser ki purani copy ho, to dobara load karo
  window.addEventListener("pageshow", function (e) {
    var nav = performance.getEntriesByType ? performance.getEntriesByType("navigation")[0] : null;
    if (!cfg.period || !(e.persisted || (nav && nav.type === "back_forward"))) return;
    var saved = sessionStorage.getItem("tallyPeriod");
    if (saved && saved !== cfg.period.from + "|" + cfg.period.to) location.reload();
  });

  // F2 Period: From / To dialog. Enter = agla / apply, Esc = cancel. cb(fromIso, toIso)
  T.period = function (fromIso, toIso, todayIso, cb, single, title) {
    openDialog(title || "Change Period",'<div style="text-align:left;display:grid;grid-template-columns:60px 1fr;gap:6px;align-items:center">' +
      (single ? "" : '<span>From</span><input class="t-in" id="dlg-in" autocomplete="off" />') + '<span>' + (single ? "As on" : "To") + '</span><input class="t-in" id="dlg-in2" autocomplete="off" /></div>' +
      '<div class="v-sub" style="margin-top:8px">Type a date such as 1-4-26 or 15-12. Enter to apply.</div>', [function () {
      var a = $("#dlg-in"), b = $("#dlg-in2");
      if (a && document.activeElement === a) { b.focus(); b.select(); return; }
      var f = a ? T.parseDate(a.value, todayIso) : fromIso, t = T.parseDate(b.value, todayIso);
      if (!f || !t) { T.toast("Enter valid dates."); return; }
      if (f > t) { T.toast("The From date is after the To date."); return; }
      closeDialog(); cb(f, t);
    }, closeDialog]);
    var a2 = $("#dlg-in"), b2 = $("#dlg-in2");
    if (a2) a2.value = T.showDate(fromIso); b2.value = T.showDate(toIso);
    (a2 || b2).focus(); (a2 || b2).select();
  };
  // Popup (voucher ke andar Alt+C): screen band karne ke liye upar wale page ko bata do
  T.leave = function () {
    if (cfg.popup) window.parent.postMessage({ tally: "close" }, location.origin); else if (atOverStart()) closeOver(); else location.href = cfg.back;
  };
  T.goBack = function () {
    if (cfg.popup) { T.leave(); return; }
    if (atOverStart()) { closeOver(); return; }
    if (cfg.back === "history") {
      if (history.length > 1 && document.referrer && document.referrer.indexOf(location.host) > -1) history.back(); else location.href = cfg.gateway || "/tally";
    } else if (cfg.back) location.href = cfg.back;
  };

  /* ---------- Rows (report / menu): Up / Down / Enter ---------- */
  var rowsState = null;
  T.rows = function (selector, opts) {
    var els = $$(selector); if (!els.length) return;
    opts = opts || {};
    var idx = Math.max(0, els.findIndex(function (e) { return e.hasAttribute("data-start"); }));
    function paint() { els.forEach(function (r, i) { r.classList.toggle("sel", i === idx); }); if (els[idx].scrollIntoView) els[idx].scrollIntoView({ block: "nearest" }); }
    els.forEach(function (r, i) {
      r.addEventListener("click", function (e) { idx = i; paint(); if (opts.clickOpens) { go(r, e); } });
      r.addEventListener("dblclick", function (e) { go(r, e); });
    });
    function go(r, e) { var h = r.getAttribute("data-href") || r.getAttribute("href"); if (h && h !== "#") { if (e) e.preventDefault(); location.href = h; } }
    rowsState = { els: els, get idx() { return idx; }, set idx(v) { idx = v; }, paint: paint, go: go, hotkeys: !!opts.hotkeys };
    paint();
  };

  /* ---------- 7.3: report ki lines: Space = chuno, Ctrl+R = chhupao, Alt+U = wapas, Ctrl+F = filter ----------
     Lines sirf screen (aur print) par chhupti hain; totals aur Excel poori report ke hi rehte hain */
  function visibleRow(r) { return !r.classList.contains("t-hide"); }
  function stepRow(dir) {          // agli dikhne wali line par jao (chhupi hui chhod kar)
    var R = rowsState, i = R.idx;
    for (var n = 0; n < R.els.length; n++) {
      i = (i + dir + R.els.length) % R.els.length;
      if (visibleRow(R.els[i])) { R.idx = i; R.paint(); return; }
    }
  }
  T.reportLines = function () {
    var table = $("table.rep");
    if (!table || table.classList.contains("pl")) return;       // do-tarfa report (Balance Sheet / P&L): ek line me do hisab hote hain
    var lines = $$("table.rep tbody tr:not(.tot)"), undo = [], note = null;
    function current() { var r = rowsState && rowsState.els[rowsState.idx]; return r && visibleRow(r) ? r : null; }
    function repaint() {
      var gone = lines.filter(function (r) { return !visibleRow(r); }).length;
      if (!note) { note = document.createElement("div"); note.className = "rep-sub t-linenote"; table.parentNode.insertBefore(note, table); }
      note.textContent = gone ? gone + " of " + lines.length + " lines hidden. Totals and the Excel export still cover the whole report. Alt+U: show again." : "";
      if (!rowsState) return;
      // chuni hui line chhup gayi to selection dikhne wali line par (warna Alt+D chhupi line delete kar deta)
      if (!current()) { rowsState.els[rowsState.idx].classList.remove("sel"); stepRow(1); }
    }
    function hide(rows) {
      if (!rows.length) return;
      rows.forEach(function (r) { r.classList.add("t-hide"); r.classList.remove("t-mark"); });
      undo.push(rows); repaint();
    }
    T.keys["ctrl+r"] = function () {
      var marked = lines.filter(function (r) { return r.classList.contains("t-mark"); });
      hide(marked.length ? marked : current() ? [current()] : []);
    };
    T.keys["alt+u"] = function () {
      var rows = undo.pop();
      if (!rows) { T.toast("No hidden lines."); return; }
      rows.forEach(function (r) { r.classList.remove("t-hide"); });
      repaint();
    };
    T.keys["ctrl+f"] = function () {
      T.prompt("Filter lines", "Show only the lines that contain", function (text) {
        var q = text.toLowerCase();
        hide(lines.filter(function (r) { return visibleRow(r) && r.textContent.toLowerCase().indexOf(q) < 0; }));
      });
    };
    // Space alag se: T.keys me daalte to share box jaise khano me space type hi nahi hota
    document.addEventListener("keydown", function (e) {
      if (e.key !== " " || dlg || LK.open || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT|BUTTON/.test((e.target || {}).tagName || "")) return;
      var r = current(); if (!r) return;
      e.preventDefault(); r.classList.toggle("t-mark"); stepRow(1);
    });
  };

  /* ---------- 7.3: Ctrl+F1 = shortcut keys ki list ---------- */
  var HELP = [
    ["Anywhere", [["Esc", "Previous screen"], ["Enter", "Next field, or open the line"], ["Backspace", "Previous field, when the field is empty. Press again to go further back"],
      ["Alt+G", "Go To any screen. Over a half-filled entry it opens on top, Esc comes back"], ["Alt+K / Alt+Y / Alt+O", "Company / Data / Import menu"], ["Alt+E / Alt+M / Alt+P", "Export / E-mail or WhatsApp / Print"], ["Ctrl+F1", "This list"]]],
    ["Open a voucher", [["F4 F5 F6 F7", "Contra, Payment, Receipt, Journal"], ["F8 / F9", "Sales / Purchase"], ["Alt+F5 / F6 / F7", "Debit Note / Credit Note / Stock Journal"],
      ["Ctrl+F8 / Ctrl+F9", "Sales Order (Quotation) / Purchase Order"], ["Alt+F8 / Alt+F9", "Delivery Note / Receipt Note"], ["F10", "All voucher types"]]],
    ["Inside a voucher", [["Ctrl+A", "Accept"], ["F2", "Date"], ["Alt+C", "New ledger"], ["Alt+R", "Bring back the last narration of the ledger"], ["Ctrl+H", "Change mode"],
      ["Alt+X", "Cancel voucher"], ["Alt+2", "Duplicate"], ["Alt+D", "Delete"], ["Ctrl+I", "e-Invoice (sales bill)"]]],
    ["Reports", [["F2 / Alt+F2", "Period of this report / of all reports"], ["Space", "Select a line"], ["Ctrl+R / Alt+U", "Hide lines / show them again"], ["Ctrl+F", "Filter lines"],
      ["Alt+2 / Alt+D / Alt+I", "Day Book: duplicate / delete / insert voucher"], ["Alt+T", "Day Book: voucher type"], ["Alt+V / Alt+W", "Day Book: verify the line / show verified or unverified"], ["Alt+F1", "Balance Sheet: detailed"]]],
    ["Masters", [["Ctrl+Enter", "Alter the ledger or group on screen"]]]
  ];
  T.help = function () {
    var body = '<table class="rep keys">' + HELP.map(function (part) {
      return '<tbody><tr><th colspan="2">' + esc(part[0]) + "</th></tr>" +
        part[1].map(function (row) { return "<tr><td><b>" + esc(row[0]) + "</b></td><td>" + esc(row[1]) + "</td></tr>"; }).join("") + "</tbody>";
    }).join("") + '</table><div class="yn"><span class="on">OK</span></div>';
    openDialog("Shortcut Keys", body, [closeDialog]);
  };

  /* ---------- 7.3: Backspace = pichhla khaana (Tally jaisa) ----------
     Khaane me kuch likha ho to Backspace mitata hi hai; khaali ho to peeche. Capture me, taaki popup ke khane bhi chalein */
  var walked = null;      // jis khaane par Backspace se aaye: kuch badle bina dobara Backspace = aur peeche
  function fieldsIn(scope) {
    return $$("input, textarea, select", scope).filter(function (el) {
      if (el.disabled || el.readOnly || el.tabIndex < 0 || /^(hidden|file|checkbox|radio|button|submit)$/.test(el.type)) return false;
      if (scope === document && el.closest(".dlg-bg")) return false;
      return el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
    });
  }
  document.addEventListener("keydown", function (e) {
    var el = e.target;
    if (e.key !== "Backspace") { if (e.key !== "Shift") walked = null; return; }
    if (e.ctrlKey || e.altKey || e.metaKey || !el || !/^(INPUT|TEXTAREA)$/.test(el.tagName)) return;
    if (el.value !== "" && el !== walked && !el.classList.contains("sd")) return;      // sd = Dr / Cr (By / To): kabhi khaali nahi hota
    var list = fieldsIn(el.closest(".dlg-bg") || document), at = list.indexOf(el);
    if (at < 1) { if (el === walked) e.preventDefault(); return; }
    e.preventDefault(); e.stopPropagation();
    var back = list[at - 1];
    back.focus(); if (back.select) back.select();
    walked = back;
  }, true);
  document.addEventListener("input", function () { walked = null; }, true);
  document.addEventListener("mousedown", function () { walked = null; }, true);

  // Accept / message dialog ke keys (Y / Enter / N / Esc). Jin screens ke text fields Enter ko khud rok lete hain (sales / credit note), woh capture me isse call karte hain
  T.dialogKey = function (e) {
    if (!dlg || (e.target && /^dlg-in/.test(e.target.id || ""))) return false;
    var k = e.key.toLowerCase();
    e.preventDefault(); e.stopPropagation();
    if (k === "y" || k === "enter" || k === "o") dlg[0](); else if (k === "n" || k === "escape") (dlg[1] || dlg[0])();
    return true;
  };
  // Dialog khula ho par cursor peeche kisi field me ho: key sirf dialog ki hai. Capture me pakadte hain, warna wo field Enter khud kha leta aur dialog band hi nahi hota.
  document.addEventListener("keydown", function (e) {
    var bg = $(".dlg-bg");
    if (bg && bg.contains(e.target)) return;      // dialog ke andar ke input apne keys khud sambhalte hain
    if (T.dialogKey(e)) e.stopImmediatePropagation();
  }, true);

  /* ---------- Global keys ---------- */
  document.addEventListener("keydown", function (e) {
    var tag = (e.target && e.target.tagName) || "";
    var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (dlg && e.target && (e.target.id === "dlg-in" || e.target.id === "dlg-in2")) {      // prompt ka input: type karne do, Enter = OK, Esc = cancel
      if (e.key === "Enter") { e.preventDefault(); dlg[0](); } else if (e.key === "Escape") { e.preventDefault(); dlg[1](); }
      return;
    }
    if (dlg) {        // dialog khula: sirf uske keys
      var k = e.key.toLowerCase();
      e.preventDefault();
      if (k === "y" || k === "enter" || k === "o") dlg[0](); else if (k === "n" || k === "escape") (dlg[1] || dlg[0])();
      return;
    }
    if (e.key === "F1" && e.ctrlKey) { e.preventDefault(); T.help(); return; }      // 7.3: saare shortcut ki list
    if (LK.open && e.target === LK.input && lookupKey(e)) return;
    if (e.altKey && (e.key === "g" || e.key === "G")) { e.preventDefault(); if (!cfg.popup) T.openGoTo(); return; }
    // Page ke apne shortcuts: T.keys["ctrl+a"] = fn, T.keys["alt+d"] = fn
    var combo = (e.ctrlKey ? "ctrl+" : "") + (e.altKey ? "alt+" : "") + (e.shiftKey ? "shift+" : "") + e.key.toLowerCase();
    if (T.keys[combo]) { e.preventDefault(); T.keys[combo](e); return; }
    var top = { "alt+k": "company", "alt+y": "data", "alt+o": "import", "alt+e": "export" }[combo];       // 7.2: patti ke menu
    if (top) { e.preventDefault(); if (!cfg.popup) runTop(top); return; }
    // F-keys: F4-F10, Alt+F5..F9 (cfg.keys.AF5 ...), Ctrl+F8 / F9 (CF8 ...). Link sirf unke jinki permission hai
    if (/^F([4-9]|10)$/.test(e.key) && !e.shiftKey && !(e.ctrlKey && e.altKey)) {
      var fkey = (e.ctrlKey ? "C" : e.altKey ? "A" : "") + e.key;
      if (cfg.keys[fkey]) { e.preventDefault(); T.visit(cfg.keys[fkey], document.activeElement); return; }      // T.visit: bhari hui entry ho to Go To jaisa upar parat me khulta hai, entry nahi bigadti
    }
    if (e.key === "Escape") {
      e.preventDefault();
      if (typing && document.activeElement && document.activeElement.blur && !LK.open) { /* Tally: Esc = peeche */ }
      T.goBack();
      return;
    }
    if (rowsState && !typing && !e.ctrlKey && !e.altKey) {
      var R = rowsState;
      if (e.key === "ArrowDown") { e.preventDefault(); stepRow(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); stepRow(-1); }
      else if (e.key === "Enter") { e.preventDefault(); if (visibleRow(R.els[R.idx])) R.go(R.els[R.idx], e); }
      else if (R.hotkeys && e.key.length === 1) {      // Gateway: pehla akshar dabao = us item par (ek hi ho to khul jaye)
        var ch = e.key.toLowerCase(), hit = R.els.filter(function (a) { return (a.getAttribute("data-key") || "").toLowerCase() === ch; });
        if (hit.length) {           // ek hi ho to khul jaye; kai hon to har dabane par agle par (cycle), Enter se kholo
          var after = hit.filter(function (a) { return R.els.indexOf(a) > R.idx; });
          var pick = after.length ? after[0] : hit[0];
          R.idx = R.els.indexOf(pick); R.paint(); if (hit.length === 1) R.go(pick, e);
        }
      }
    }
  });

  /* ---------- Master form (Ledger / Group): Enter = agla field, last par Accept ?, Ctrl+A = seedha Accept ----------
     opts: { lookups: {key: [{id,label,right}]}, save: function(data) -> fetch Promise (JSON {success,error,message,redirect}), titles: {key: "List of Groups"} }
     HTML: <input data-f="name" [data-lookup="key"] [data-id="3"] [data-num] [data-req] [data-label="Name"]> */
  T.form = function (opts) {
    var fields = $$("[data-f]").filter(function (el) { return !el.readOnly && !el.disabled; });
    var dirty = false, busy = false;
    fields.forEach(function (el, i) {
      el.addEventListener("input", function () { dirty = true; if (el.hasAttribute("data-lookup")) delete el.dataset.id; });
      if (el.hasAttribute("data-lookup")) {
        var key = el.getAttribute("data-lookup");
        T.bindLookup(el, (opts.titles || {})[key] || "Select", function () { return opts.lookups[key] || []; }, function (it) {
          el.value = it.label; el.dataset.id = it.id; dirty = true;
          if (opts.onPick) opts.onPick(el.getAttribute("data-f"), it);
          next(i);
        });
      }
      if (el.hasAttribute("data-num")) {
        el.addEventListener("blur", function () { var v = parseFloat(el.value); if (!isNaN(v)) el.value = v.toFixed(2); });
      }
      el.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !el.hasAttribute("data-lookup")) { e.preventDefault(); e.stopPropagation(); next(i); }   // stopPropagation: warna wahi Enter naye khule dialog ko turant "Yes" kar deta
        else if (e.key === "Escape" && !(LK.open && LK.input === el)) { e.preventDefault(); e.stopPropagation(); quit(); }
      });
      el.addEventListener("focus", function () { if (el.select) el.select(); });
    });
    // Chhupa hua khaana (jaise bank detail "No" par) chhod kar agle dikhne wale par jao
    function hidden(el) { return el.offsetParent === null; }
    function next(i) {
      var j = i + 1;
      while (j < fields.length && hidden(fields[j])) j++;
      if (j < fields.length) fields[j].focus(); else accept();
    }
    function quit() {
      if (dirty) T.accept("Quit without saving?", T.leave); else T.leave();
    }
    function collect() {
      var data = {};
      for (var i = 0; i < fields.length; i++) {
        var el = fields[i], name = el.getAttribute("data-f"), label = el.getAttribute("data-label") || name;
        var value = el.hasAttribute("data-lookup") ? (el.dataset.id === undefined ? "" : el.dataset.id) : el.value.trim();
        if (el.hasAttribute("data-req") && value === "" && !hidden(el)) {
          T.message("Required", (el.hasAttribute("data-lookup") ? "Choose " + label + " from the list." : label + " is required."));
          el.focus(); return null;
        }
        data[name] = value;
      }
      return data;
    }
    function accept() {
      if (busy) return;
      var data = collect(); if (!data) return;
      T.accept("Accept ?", function () {
        busy = true;
        var body = new URLSearchParams(data);
        opts.save(body).then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
          .then(function (res) {
            busy = false;
            if (res.success && cfg.popup) { dirty = false; window.parent.postMessage({ tally: "ledger", ledger: res.ledger, message: res.message }, location.origin); }
            else if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
            else T.message("Error", res.error || "Could not save.");
          }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
      });
    }
    T.dirty = function () { return dirty; };
    T.keys["ctrl+a"] = accept;
    T.keys["escape"] = quit;      // cursor kisi field me na ho tab bhi Esc pehle "Quit without saving?" pooche
    if (fields.length) fields[0].focus();
    return { accept: accept, quit: quit };
  };

  // Save ke baad aane wale ?msg=... ko toast me dikhao
  T.showMsg = function () {
    var m = new URLSearchParams(location.search).get("msg");
    if (m) { T.toast(m); history.replaceState(null, "", location.pathname); }
  };

  T.init = function (c) {
    cfg = Object.assign(cfg, c || {});
    if (inOver) {
      if (location.pathname === path(cfg.gateway)) { closeOver(); return; }      // parat me Gateway ka matlab: wapas entry par
      document.body.classList.add("over");
    }
    var g = $("#t-goto"); if (g) g.addEventListener("click", T.openGoTo);
    var x = $(".t-title .x");
    if (x && (cfg.popup || inOver)) x.addEventListener("click", function (e) { e.preventDefault(); if (cfg.popup) T.leave(); else closeOver(); });
    T.showMsg();
    // ERP ke page par Alt+G daba kar aaye (?goto=1): list khud khol do
    if (new URLSearchParams(location.search).get("goto")) { history.replaceState(null, "", location.pathname); T.openGoTo(); }
    $$("[data-fkey]").forEach(function (el) { /* side panel ke links normal <a> hain */ });
  };
})();

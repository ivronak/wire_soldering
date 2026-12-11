/* tally_voucher.js — Tally-style voucher entry (Contra / Payment / Receipt / Journal). Data window.VOUCHER se (app/tally/vouchers.py).
   Single entry (Payment / Receipt / Contra): "Account" (cash / bank) + Particulars (ledger + amount). Double entry (Journal, ya Ctrl+H): har line Dr / Cr.
   Enter = agla field, khaali ledger par Enter = narration, narration par Enter = Accept ?, Ctrl+A = Accept, Alt+X = Cancel voucher (alter me).
   Paise integer me jodte hain (float ka farak nahi). Save fetch se JSON POST; galti par message box. */
(function () {
  var V = window.VOUCHER, T = window.Tally;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var single = V.mode === "single";
  var LEDGERS = V.ledgers, BY_ID = {};
  LEDGERS.forEach(function (l) { BY_ID[l.id] = l; });
  var rows = [], account = null, dirty = false, busy = false, dateIso = V.date;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

  function cents(s) { var n = parseFloat(String(s).replace(/,/g, "")); return isNaN(n) ? 0 : Math.round(n * 100); }
  function inr(c) { return (c / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function isoToDate(iso) { var p = iso.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function dateToIso(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }

  /* ---------- Date: "9", "9-12", "9-12-2026", "9/12/26" -> ISO ---------- */
  function parseDate(text) { return T.parseDate(text, V.today); }
  function showDate() {
    var d = isoToDate(dateIso);
    $("#v-date").value = d.getDate() + "-" + MON[d.getMonth()] + "-" + d.getFullYear();
    $("#v-day").textContent = DAYS[d.getDay()];
  }

  /* ---------- Layout ---------- */
  function buildHead() {
    $("#v-no").textContent = "No. " + V.number;
    $("#thead").innerHTML = single
      ? '<tr><th>Particulars</th><th class="n" style="width:170px">Amount</th></tr>'
      : '<tr><th style="width:56px"></th><th>Particulars</th><th class="n" style="width:150px">Debit</th><th class="n" style="width:150px">Credit</th></tr>';
    $("#acc-wrap").style.display = single ? "" : "none";
    $("#tot-c").style.display = single ? "none" : "inline-block";
  }

  function ledgerFilter(row) {
    return function () {
      var t = V.type;
      return LEDGERS.filter(function (l) {
        if (t === "Contra") return l.cashbank;
        if (t === "Journal") return !l.cashbank;
        return !(single && account && l.id === account.id);
      }).map(function (l) { return { id: l.id, label: l.label, right: l.bal, data: l }; });
    };
  }

  function setAccount(l) {
    account = l; $("#acc").value = l.label;
    $("#accbal").innerHTML = 'Current balance : <span class="red">' + l.bal + "</span>";
    dirty = true;
  }

  function sideText(side) { return side === "Dr" ? "By" : "To"; }      // Tally: Debit line "By", Credit line "To" (data me Dr / Cr hi rehta hai)

  function addRow(init, noFocus) {
    var r = { l: init.l || null, amt: init.amt || "", side: init.side || (single ? V.particularsSide : "Dr"), refs: init.refs || [] };
    var tr = document.createElement("tr"); r.el = tr;
    var name = r.l ? r.l.label.replace(/"/g, "&quot;") : "";
    tr.innerHTML = single
      ? '<td><input class="t-in bold lg" autocomplete="off" size="30" value="' + name + '"><div class="v-sub cb"></div></td><td class="n"><input class="t-in num am" value="' + (r.amt || "") + '"></td>'
      : '<td><input class="t-in sd" size="3" value="' + sideText(r.side) + '"></td><td><input class="t-in bold lg" autocomplete="off" size="30" value="' + name + '"><div class="v-sub cb"></div></td>' +
        '<td class="n"><input class="t-in num am dr" value="' + (r.side === "Dr" ? (r.amt || "") : "") + '"></td><td class="n"><input class="t-in num am cr" value="' + (r.side === "Cr" ? (r.amt || "") : "") + '"></td>';
    $("#rows").appendChild(tr); rows.push(r);
    var lg = $(".lg", tr), sd = $(".sd", tr), ams = Array.prototype.slice.call(tr.querySelectorAll(".am"));
    function amountEl() { return single ? ams[0] : (r.side === "Dr" ? ams[0] : ams[1]); }
    function showBal() { $(".cb", tr).innerHTML = r.l ? "Cur Bal: " + r.l.bal : ""; }
    showBal();
    r.pick = function (l) { r.l = l; lg.value = l.label; showBal(); dirty = true; amountEl().focus(); };
    T.bindLookup(lg, "List of Ledger Accounts", ledgerFilter(r), function (it) { r.pick(it.data); });
    lg.addEventListener("input", function () { r.l = null; r.refs = []; showBal(); dirty = true; });
    lg.addEventListener("keydown", function (e) {
      // Khaali ledger par Enter (pehli row ke baad) = particulars khatam, narration par
      if (e.key === "Enter" && !lg.value.trim() && rows.indexOf(r) > 0) { e.preventDefault(); e.stopPropagation(); T.lookupClose(); $("#narr").focus(); }
    });
    ams.forEach(function (am) {
      am.addEventListener("input", function () {
        var clean = am.value.replace(/[^0-9.]/g, "");          // amount me sirf digit aur point
        if (clean !== am.value) am.value = clean;
        r.amt = am.value; dirty = true; totals();
      });
      am.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return;
        e.preventDefault(); e.stopPropagation();
        r.amt = am.value; totals();
        if (cents(r.amt) <= 0) { T.message("Error", "Amount cannot be zero."); return; }
        am.value = r.amt = (cents(r.amt) / 100).toFixed(2);       // Tally jaisa: 10 likho to 10.00 dikhe
        askBills(r, function () {
          var last = rows.indexOf(r) === rows.length - 1;
          if (!last) { $(".lg", rows[rows.indexOf(r) + 1].el).focus(); return; }
          if (single) { addRow({}); return; }
          var diff = sumSide("Dr") - sumSide("Cr");        // Journal: balance ho gaya to narration, nahi to ulti taraf ki agli line balancing figure ke saath
          if (diff === 0) { $("#narr").focus(); return; }
          addRow({ side: diff > 0 ? "Cr" : "Dr", amt: (Math.abs(diff) / 100).toFixed(2) });
        });
      });
    });
    if (sd) {
      sd.addEventListener("keydown", function (e) {
        var k = e.key.toLowerCase();
        if (k === "d" || k === "b" || k === "c" || k === "t") {         // B / D = By (Debit), T / C = To (Credit)
          e.preventDefault(); r.side = (k === "d" || k === "b") ? "Dr" : "Cr"; sd.value = sideText(r.side);ams.forEach(function (a) { a.value = ""; }); r.amt = ""; dirty = true; totals();
        } else if (k === "enter") { e.preventDefault(); e.stopPropagation(); lg.focus(); }
      });
    }
    if (!noFocus) (sd || lg).focus();
    totals();
    return r;
  }

  /* ---------- Bill-wise Details (Receipt: customer, Payment: vendor) ----------
     Party ki amount ke baad baaki bills ki list: har bill ke saamne kitna lagana hai. Jo bacha wo "On Account" (advance). Enter = agla, aakhri par OK, Esc = chhodo. */
  function needsBills(r) {
    if (!r.l || !r.l.party || !V.urls.bills) return false;
    var side = single ? V.particularsSide : r.side;
    return (V.type === "Receipt" && side === "Cr" && r.l.party === "customer") || (V.type === "Payment" && side === "Dr" && r.l.party === "vendor");
  }
  function askBills(r, done) {
    if (!needsBills(r)) { done(); return; }
    var url = V.urls.bills + "?ledger=" + r.l.id + (V.alter ? "&voucher=" + V.alter : "");
    fetch(url).then(function (x) { return x.json(); }).then(function (res) {
      var bills = (res && res.bills) || [];
      if (!bills.length) { r.refs = []; T.toast("No pending bills. The amount stays On Account."); done(); return; }
      showBills(r, bills, done);
    }).catch(function () { T.message("Error", "Could not load the pending bills."); });
  }
  function showBills(r, bills, done) {
    var amount = cents(r.amt), have = {};
    (r.refs || []).forEach(function (x) { have[x.doc] = x.cents; });
    var haveSum = Object.keys(have).reduce(function (s, k) { return s + have[k]; }, 0);
    if (!haveSum || haveSum > amount) {            // pehli baar (ya amount ghat gayi): purane bill se bharna shuru
      have = {}; var left = amount;
      bills.forEach(function (b) { var take = Math.min(Math.round(b.pending * 100), left); if (take > 0) { have[b.id] = take; left -= take; } });
    }
    var body = '<div style="text-align:left"><div style="margin-bottom:6px">Bill-wise Details for <b>' + T.esc(r.l.label) + '</b> &nbsp; Amount: <b>' + inr(amount) + '</b></div>' +
      '<table class="rep bills"><thead><tr><th>Ref No.</th><th>Date</th><th>Due on</th><th class="n">Pending</th><th class="n">Amount</th></tr></thead><tbody>' +
      bills.map(function (b) {
        return '<tr><td><b>' + T.esc(b.no) + '</b>' + (b.ref ? ' <span class="v-sub">(' + T.esc(b.ref) + ')</span>' : '') + '</td><td>' + T.showDate(b.date) + '</td><td>' + T.showDate(b.due) + '</td><td class="n">' + inr(Math.round(b.pending * 100)) +
          '</td><td class="n"><input class="t-in num bill-in" data-doc="' + b.id + '" data-max="' + Math.round(b.pending * 100) + '" value="' + (have[b.id] ? (have[b.id] / 100).toFixed(2) : "") + '"></td></tr>';
      }).join("") + '</tbody></table><div style="margin-top:8px">On Account: <b id="bill-onacc"></b> <span id="bill-err" class="red" style="margin-left:12px"></span></div>' +
      '<div class="v-sub" style="margin-top:6px">Enter: next / OK &nbsp; Esc: skip &nbsp; Left blank = On Account</div></div>';
    function inputs() { return Array.prototype.slice.call(document.querySelectorAll(".bill-in")); }
    function sum() { return inputs().reduce(function (s, i) { return s + cents(i.value); }, 0); }
    function refresh() { $("#bill-onacc").textContent = inr(Math.max(amount - sum(), 0)); }
    function ok() {
      var err = "", list = [];
      inputs().forEach(function (i) {
        var c = cents(i.value); if (!c) return;
        if (c > +i.dataset.max) err = "An amount is more than the pending balance of its bill.";
        list.push({ doc: +i.dataset.doc, cents: c });
      });
      if (!err && sum() > amount) err = "The bills total " + inr(sum()) + ", which is more than the amount " + inr(amount) + ".";
      if (err) { $("#bill-err").textContent = err; return; }
      r.refs = list; dirty = true; T.dialog.close(); done();
    }
    function skip() { T.dialog.close(); done(); }
    T.dialog.open("Bill-wise Details", body, [ok, skip]);
    var ins = inputs();
    ins.forEach(function (inp, i) {
      inp.addEventListener("keydown", function (e) {
        e.stopPropagation();                         // dialog ke global keys (Enter / Esc) se pehle hum sambhalte hain
        if (e.key === "Enter") { e.preventDefault(); if (i + 1 < ins.length) { ins[i + 1].focus(); ins[i + 1].select(); } else ok(); }
        else if (e.key === "Escape") { e.preventDefault(); skip(); }
        else if (e.key === "ArrowDown" && i + 1 < ins.length) { e.preventDefault(); ins[i + 1].focus(); }
        else if (e.key === "ArrowUp" && i > 0) { e.preventDefault(); ins[i - 1].focus(); }
      });
      inp.addEventListener("input", function () { var clean = inp.value.replace(/[^0-9.]/g, ""); if (clean !== inp.value) inp.value = clean; $("#bill-err").textContent = ""; refresh(); });
      inp.addEventListener("focus", function () { inp.select(); });
    });
    refresh(); ins[0].focus();
  }

  function sumSide(side) {
    return rows.reduce(function (s, r) { return s + ((single ? V.particularsSide : r.side) === side ? cents(r.amt) : 0); }, 0);
  }
  function totals() {
    if (single) { $("#tot-d").textContent = inr(sumSide(V.particularsSide)); }
    else { $("#tot-d").textContent = inr(sumSide("Dr")); $("#tot-c").textContent = inr(sumSide("Cr")); }
  }

  /* ---------- Accept / Save ---------- */
  function buildLines() {
    var used = rows.filter(function (r) { return r.l && cents(r.amt) > 0; });
    if (single && !account) { T.message("Error", "Select the Account ledger first."); $("#acc").focus(); return null; }
    if (!used.length) { T.message("Error", "Enter at least one ledger with an amount."); return null; }
    var lines = used.map(function (r) { return { ledger: r.l.id, side: single ? V.particularsSide : r.side, amount: (cents(r.amt) / 100).toFixed(2) }; });
    if (single) {
      var total = used.reduce(function (s, r) { return s + cents(r.amt); }, 0);
      lines.unshift({ ledger: account.id, side: V.particularsSide === "Dr" ? "Cr" : "Dr", amount: (total / 100).toFixed(2) });
    } else if (sumSide("Dr") !== sumSide("Cr")) {
      T.message("Error", "Total debit and total credit are not equal (difference " + inr(Math.abs(sumSide("Dr") - sumSide("Cr"))) + ").");
      return null;
    }
    return lines;
  }
  function post(url, body) {
    busy = true;
    return fetch(url, { method: "POST", body: body })
      .then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
      .then(function (res) {
        busy = false;
        if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
        else T.message("Error", res.error || "Could not save.");
      }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
  }
  function accept() {
    if (busy) return;
    var lines = buildLines(); if (!lines) return;
    T.accept("Accept ?", function () {
      var refs = [];
      rows.forEach(function (r) { if (r.l && needsBills(r)) (r.refs || []).forEach(function (x) { refs.push({ ledger: r.l.id, doc: x.doc, amount: (x.cents / 100).toFixed(2) }); }); });
      post(V.urls.save, new URLSearchParams({ date: dateIso, narration: $("#narr").value, lines: JSON.stringify(lines), refs: JSON.stringify(refs), mode: V.mode }));
    });
  }
  function cancelVoucher() {
    if (!V.urls.cancel) return;
    T.prompt("Cancel voucher " + V.voucherNo, "Reason for cancelling", function (reason) {
      post(V.urls.cancel, new URLSearchParams({ reason: reason }));
    });
  }
  function quit() {
    var back = T.back();
    if (dirty) T.accept("Quit without saving?", function () { location.href = back; }); else location.href = back;
  }

  /* ---------- Start ---------- */
  buildHead(); showDate();
  $("#narr").value = V.narration || "";
  var dateEl = $("#v-date");
  dateEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); commitDate(); (single ? $("#acc") : $(".sd") || $(".lg")).focus(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); quit(); }
  });
  function commitDate() {
    var iso = parseDate(dateEl.value);
    if (iso && iso > V.today) { T.message("Error", "The voucher date cannot be in the future."); iso = null; }
    if (iso) { dateIso = iso; dirty = true; }
    showDate();
  }
  dateEl.addEventListener("focus", function () { dateEl.select(); });
  dateEl.addEventListener("blur", commitDate);

  if (single) {
    var accEl = $("#acc");
    T.bindLookup(accEl, "List of Ledger Accounts", function () {
      return LEDGERS.filter(function (l) { return l.cashbank; }).map(function (l) { return { id: l.id, label: l.label, right: l.bal, data: l }; });
    }, function (it) { setAccount(it.data); (rows[0] ? $(".lg", rows[0].el) : addRow({}).el.querySelector(".lg")).focus(); });
    accEl.addEventListener("input", function () { account = null; $("#accbal").textContent = ""; dirty = true; });
    accEl.addEventListener("keydown", function (e) { if (e.key === "Escape" && !document.querySelector(".lookup.open")) { e.preventDefault(); e.stopPropagation(); quit(); } });
  }
  // Alter ya Duplicate (Alt+2): purani lines bharo. Duplicate me V.alter khaali hota hai, isliye save naya voucher banata hai.
  if (V.alter || V.copy) {
    if (single && V.account) setAccount(BY_ID[V.account]);
    var refsTaken = {};
    V.lines.forEach(function (ln) {
      var refs = [];
      if (!refsTaken[ln.ledger]) {           // ek ledger ke refs pehli hi row par
        refs = (V.refs || []).filter(function (x) { return x.ledger === ln.ledger; }).map(function (x) { return { doc: x.doc, cents: cents(x.amount) }; });
        if (refs.length) refsTaken[ln.ledger] = true;
      }
      addRow({ l: BY_ID[ln.ledger] || { id: ln.ledger, label: "(inactive ledger)", bal: "" }, amt: ln.amount, side: ln.side, refs: refs }, true);
    });
    dirty = !!V.copy;      // duplicate abhi save nahi hua: Esc pehle poochega
    $("#narr").focus();
  } else if (single) {
    $("#acc").focus();
  } else {
    addRow({});
  }
  $("#narr").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); quit(); }
  });
  $("#narr").addEventListener("input", function () { dirty = true; });
  T.keys["ctrl+a"] = accept;
  T.keys["escape"] = quit;      // list band karne ke baad wala Esc bhi bhara hua data bina pooche na phenke
  T.keys["f2"] = function () { dateEl.focus(); };        // Tally: F2 = date badlo
  if (V.alter) T.keys["alt+x"] = cancelVoucher;
  if (V.urls.duplicate) T.keys["alt+2"] = function () { location.href = V.urls.duplicate; };

  /* ---------- Alt+C: entry chhode bina naya ledger (Tally jaisa) ----------
     Ledger Creation screen isi page ke upar (iframe) khulti hai. Ban-te hi tally.js yahan message bhejta hai aur ledger usi khaane me bhar jata hai. */
  var popup = null;
  function openNewLedger() {
    if (popup) return;
    var el = document.activeElement, isAcc = !!el && el.id === "acc";
    var row = rows.filter(function (r) { return $(".lg", r.el) === el; })[0];
    if (!isAcc && !row) { T.message("Create ledger", "Place the cursor on a ledger field, then press Alt+C."); return; }
    T.lookupClose();
    var box = document.createElement("div"); box.className = "t-popup";
    var frame = document.createElement("iframe"); frame.src = V.urls.newLedger; frame.title = "Ledger Creation";
    frame.onload = function () {
      frame.contentWindow.focus();
      var name = frame.contentDocument.querySelector('[data-f="name"]');
      if (name) name.focus();
    };
    box.appendChild(frame); document.body.appendChild(box);
    popup = { box: box, field: el, row: row, isAcc: isAcc };
  }
  window.addEventListener("message", function (e) {
    if (!popup || e.origin !== location.origin || !e.data || !e.data.tally) return;
    var p = popup; popup = null; p.box.remove(); window.focus();
    var l = e.data.ledger;
    if (e.data.tally !== "ledger" || !l) { p.field.focus(); return; }        // Esc: kuch nahi bana
    LEDGERS.push(l); BY_ID[l.id] = l;
    LEDGERS.sort(function (a, b) { return a.label.localeCompare(b.label); });
    var fits = p.isAcc ? l.cashbank : ledgerFilter(p.row)().some(function (i) { return i.id === l.id; });
    if (!fits) { p.field.focus(); T.message("Ledger created", "\"" + l.label + "\" was created, but it cannot be used in this field."); return; }
    if (p.isAcc) { setAccount(l); (rows[0] ? $(".lg", rows[0].el) : $(".lg", addRow({}).el)).focus(); }
    else { p.row.refs = []; p.row.pick(l); }
    T.toast(e.data.message);
  });
  if (V.urls.newLedger) T.keys["alt+c"] = openNewLedger;
  if (V.urls["delete"]) T.keys["alt+d"] = function () { T.accept("Delete ?", function () { post(V.urls["delete"], new URLSearchParams()); }); };
  if (V.urls.toggle) T.keys["ctrl+h"] = function () { if (dirty) T.accept("Change mode? Entered data will be lost.", function () { location.href = V.urls.toggle; }); else location.href = V.urls.toggle; };
  var sdt = $("#side-date"); if (sdt) sdt.addEventListener("click", function (e) { e.preventDefault(); $("#v-date").focus(); $("#v-date").select(); });
  var sa = $("#side-accept");if (sa) sa.addEventListener("click", function (e) { e.preventDefault(); accept(); });
  var sc = $("#side-cancel"); if (sc) sc.addEventListener("click", function (e) { e.preventDefault(); cancelVoucher(); });
})();

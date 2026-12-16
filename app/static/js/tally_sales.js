/* tally_sales.js — Tally Sales Voucher (F8). Data window.SALES (app/tally/sales.py).
   Flow: Party -> Order -> Delivery Note(s) (Space = select) -> Rate / Disc per item -> Charges -> Narration -> Ctrl+A.
   Total server ke /preview se aata hai (wahi calc_tax jo invoice banate waqt chalta hai), isliye screen aur invoice ka total hamesha ek. Paise integer me. */
(function () {
  var S = window.SALES, T = window.Tally;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var party = null, quote = null, dateIso = S.today, busy = false, dirty = false, timer = null;
  var picked = {};                 // challan id -> true
  var items = [];                  // {line, el, rate, disc}
  var charges = [];                // {charge, effect, amount, el}
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

  function inr(n) { return Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function showDate() {
    var p = dateIso.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2]);
    $("#s-date").value = d.getDate() + "-" + MON[d.getMonth()] + "-" + d.getFullYear(); $("#s-day").textContent = DAYS[d.getDay()];
  }
  function commitDate() {
    var iso = T.parseDate($("#s-date").value, S.today);
    if (iso && iso > S.today) { T.message("Error", "The voucher date cannot be in the future."); iso = null; }
    if (iso) { dateIso = iso; dirty = true; schedule(); }     // tareekh badli to GST rate bhi badal sakta hai
    showDate();
  }

  /* ---------- Dispatch Details + Party Details (Tally ke popup) ---------- */
  var dispatch = null, buyer = null;          // null = user ne kuch nahi badla, default chalega
  // Chune hue delivery notes me se ek field, bina dohraye
  function fromNotes(key) {
    var out = [];
    quote.challans.forEach(function (c) { if (picked[c.id] && c[key] && out.indexOf(c[key]) < 0) out.push(c[key]); });
    return out.join(", ");
  }
  function dispatchValues() {
    return dispatch || { doc_no: "", through: fromNotes("transporter"), destination: "", carrier: "", lr_no: fromNotes("lr_no"), lr_date: "", vehicle: fromNotes("vehicle") };
  }
  function buyerValues() { return buyer || Object.assign({}, party.buyer); }

  // fields = [key, label, readonly?]. Enter = agla khaana, aakhri par OK. Ctrl+A = OK. Esc = bina badle aage.
  function detailsDialog(title, fields, values, onChange, next) {
    var body = '<div style="text-align:left;display:grid;grid-template-columns:170px 300px;gap:3px 8px;align-items:center">' +
      fields.map(function (f) { return "<span>" + f[1] + '</span><input class="t-in det" style="width:100%;margin:0" data-k="' + f[0] + '" autocomplete="off"' + (f[2] ? ' readonly tabindex="-1"' : ' maxlength="100"') + ">"; }).join("") +
      '</div><div class="v-sub" style="margin-top:8px;text-align:left">Enter: next &nbsp; Ctrl+A: OK &nbsp; Esc: skip</div>';
    function done() { T.dialog.close(); setTimeout(next, 0); }
    function ok() {
      var out = Object.assign({}, values), changed = false;
      inputs.forEach(function (i) { if (!i.readOnly) { out[i.dataset.k] = i.value.trim(); if (out[i.dataset.k] !== (values[i.dataset.k] || "")) changed = true; } });
      if (changed) { onChange(out); dirty = true; }
      done();
    }
    T.dialog.open(title, body, [ok, done]);
    var inputs = Array.prototype.slice.call(document.querySelectorAll(".det"));
    var open = inputs.filter(function (i) { return !i.readOnly; });
    inputs.forEach(function (i) {
      i.value = values[i.dataset.k] || "";
      i.addEventListener("keydown", function (e) {
        e.stopPropagation();
        if (e.key === "Escape") { e.preventDefault(); done(); }
        else if (e.ctrlKey && e.key.toLowerCase() === "a") { e.preventDefault(); ok(); }
        else if (e.key === "Enter") { e.preventDefault(); var n = open[open.indexOf(i) + 1]; if (n) { n.focus(); n.select(); } else ok(); }
      });
    });
    open[0].focus(); open[0].select();
  }
  function showDispatch(next) {
    var values = Object.assign({ notes: quote.challans.filter(function (c) { return picked[c.id]; }).map(function (c) { return c.no; }).join(", ") }, dispatchValues());
    detailsDialog("Dispatch Details", [["notes", "Delivery Note No(s)", true], ["doc_no", "Dispatch Doc No."], ["through", "Dispatched through"], ["destination", "Destination"],
      ["carrier", "Carrier Name / Agent"], ["lr_no", "LR-RR No."], ["lr_date", "LR-RR Date"], ["vehicle", "Motor Vehicle No."]], values, function (v) { delete v.notes; dispatch = v; }, next);
  }
  function showBuyer(next) {
    detailsDialog("Party Details", [["buyer", "Buyer (Bill to)", true], ["mailing_name", "Mailing Name"], ["address", "Address"], ["state", "State", true], ["country", "Country", true],
      ["reg_type", "GST Registration Type", true], ["gstin", "GSTIN/UIN", true], ["place_of_supply", "Place of Supply", true]], buyerValues(), function (v) { buyer = v; }, next);
  }

  /* ---------- Party / Order ---------- */
  function setParty(p) {
    party = p; $("#s-party").value = p.label; $("#s-bal").innerHTML = 'Current balance : <span class="red">' + p.bal + "</span>"; dirty = true;
    quote = null; $("#s-order").value = ""; $("#s-po").textContent = ""; clearItems();
    if (p.quotations.length === 1) { setOrder(p.quotations[0]); } else { $("#s-order").focus(); }
  }
  function clearItems() { items = []; $("#s-rows").innerHTML = ""; picked = {}; $("#s-dns").innerHTML = '<span class="v-sub">choose the order first</span>'; totalsReset(); }
  function setOrder(q) {
    quote = q; $("#s-order").value = q.no; $("#s-po").textContent = q.po ? "Customer PO: " + q.po : ""; dirty = true;
    picked = {}; q.challans.forEach(function (c) { picked[c.id] = true; });
    dispatch = null; buyer = null;
    renderDns(); renderItems();
    function carryOn() { if (q.challans.length > 1) { var cb = $("#s-dns input"); if (cb) cb.focus(); } else focusItem(0, "rate"); }
    setTimeout(function () { showDispatch(function () { showBuyer(carryOn); }); }, 0);       // Tally jaisa: party / order ke baad dono popup
  }
  function renderDns() {
    $("#s-dns").innerHTML = quote.challans.map(function (c) {
      return '<label style="margin-right:14px"><input type="checkbox" data-c="' + c.id + '"' + (picked[c.id] ? " checked" : "") + "> " + T.esc(c.no) + ' <span class="v-sub">(' + T.esc(c.date) + ")</span></label>";
    }).join("");
    Array.prototype.forEach.call(document.querySelectorAll("#s-dns input"), function (cb, i, all) {
      cb.addEventListener("change", function () { picked[cb.dataset.c] = cb.checked; renderItems(); });
      cb.addEventListener("keydown", function (e) {
        // Sirf Enter / Esc yahan roko; baaki keys (Ctrl+A, F2, F4-F9) global handler tak jani chahiye
        if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (i + 1 < all.length) all[i + 1].focus(); else focusItem(0, "rate"); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); quit(); }
      });
    });
  }
  function qtyOf(line) {
    var q = 0;
    quote.challans.forEach(function (c) { if (picked[c.id]) q += (c.lines[String(line.line_id)] || 0); });
    return Math.round(q * 10000) / 10000;
  }

  /* ---------- Items ---------- */
  function renderItems() {
    var old = {}; items.forEach(function (it) { old[it.line.line_id] = it; });
    items = []; $("#s-rows").innerHTML = "";
    quote.lines.forEach(function (line) {
      var qty = qtyOf(line); if (qty <= 0) return;
      var prev = old[line.line_id];
      var it = { line: line, qty: qty, rate: prev ? prev.rate : String(line.rate), disc: prev ? prev.disc : String(line.discount) };
      var tr = document.createElement("tr"); it.el = tr;
      tr.innerHTML = '<td><b>' + T.esc(line.product) + '</b> <span class="v-sub">' + T.esc(line.code) + '</span></td><td class="n">' + qty + " " + T.esc(line.unit) +
        '</td><td class="n"><input class="t-in num r" value="' + it.rate + '"></td><td class="n"><input class="t-in num d" value="' + it.disc + '"></td><td class="n g">' + line.gst + '</td><td class="n a">-</td>';
      $("#s-rows").appendChild(tr); items.push(it);
      addLastRate(it);
      var ri = $(".r", tr), di = $(".d", tr);
      [ri, di].forEach(function (inp) { inp.addEventListener("focus", function () { current = it; }); });
      [ri, di].forEach(function (inp) {
        inp.addEventListener("input", function () { var c = inp.value.replace(/[^0-9.]/g, ""); if (c !== inp.value) inp.value = c; it.rate = ri.value; it.disc = di.value; dirty = true; schedule(); });
        inp.addEventListener("focus", function () { inp.select(); });
      });
      ri.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); di.focus(); } });
      di.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return;
        e.preventDefault(); e.stopPropagation();
        var i = items.indexOf(it); if (i + 1 < items.length) focusItem(i + 1, "rate"); else focusCharge(0, "name");
      });
    });
    if (!charges.length && quote.charges && quote.charges.length) {         // quotation ke charges (pehle invoice par) pehle se
      quote.charges.forEach(function (c) { var m = S.charges.filter(function (x) { return x.id === c.charge_id; })[0]; if (m) addCharge({ charge: m, effect: c.effect, amount: String(c.amount) }); });
    }
    if (!charges.length) addCharge({});
    schedule();
  }
  function focusItem(i, which) { var it = items[i]; if (!it) { focusCharge(0, "name"); return; } var el = $(which === "rate" ? ".r" : ".d", it.el); el.focus(); }

  /* ---------- 5.9: pichhla rate ---------- */
  var current = null;          // cursor jis item par tha (Alt+L isi ka)
  function money(n) { return Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 4 }); }
  function marginText(s) { return s.margin === null || s.margin === undefined ? "" : s.margin.toFixed(2) + "%"; }
  function describe(s, unit) {
    return money(s.rate) + (s.disc ? " less " + s.disc + "%" : "") + " on " + s.date + " (" + s.no + ", " + s.qty + " " + unit + ")" + (marginText(s) ? ", margin " + marginText(s) : "");
  }
  // Item ki line ke neeche: is party ko pichhli baar kitne me diya; kabhi nahi diya to kisi aur ko kitne me
  function addLastRate(it) {
    var last = it.line.last, mine = last.party[0], other = last.others[0];
    var text = mine ? "Last to this party: " + describe(mine, it.line.unit)
      : other ? "Not billed to this party before. Last billed to " + other.party + ": " + describe(other, it.line.unit)
      : "No earlier bill for this item.";
    var tr = document.createElement("tr"); tr.className = "lr";
    tr.innerHTML = '<td colspan="6"><span class="v-sub">' + T.esc(text) + "</span>" + (last.party.length + last.others.length > 1 ? '<a href="#">Alt+L: earlier rates</a>' : "") + "</td>";
    $("#s-rows").appendChild(tr);
    var more = $("a", tr);
    if (more) more.addEventListener("click", function (e) { e.preventDefault(); showRates(it); });
  }
  function showRates(it) {
    var margin = it.line.last.party.concat(it.line.last.others).some(function (s) { return s.margin !== undefined; });
    function part(title, rows) {
      var head = '<tr class="grp"><td colspan="' + (margin ? 7 : 6) + '">' + title + "</td></tr>";
      if (!rows.length) return head + '<tr><td colspan="' + (margin ? 7 : 6) + '" class="v-sub">No bill yet.</td></tr>';
      return head + rows.map(function (s) {
        return "<tr><td>" + s.date + "</td><td>" + T.esc(s.no) + "</td><td>" + T.esc(s.party) + '</td><td class="n">' + s.qty + " " + T.esc(it.line.unit) + '</td><td class="n">' + money(s.rate) +
          '</td><td class="n">' + (s.disc || "") + "</td>" + (margin ? '<td class="n">' + marginText(s) + "</td>" : "") + "</tr>";
      }).join("");
    }
    T.dialog.open("Earlier rates - " + it.line.product,
      '<table class="rep lasts"><thead><tr><th>Date</th><th>Bill No.</th><th>Party</th><th class="n">Quantity</th><th class="n">Rate</th><th class="n">Disc %</th>' + (margin ? '<th class="n">Margin</th>' : "") + "</tr></thead><tbody>" +
      part("This party", it.line.last.party) + part("Other parties", it.line.last.others) + '</tbody></table><div class="v-sub" style="margin-top:8px">Enter or Esc: close</div>',
      [T.dialog.close]);
  }

  /* ---------- Charges ---------- */
  function addCharge(init) {
    var c = { charge: init.charge || null, effect: init.effect || "add", amount: init.amount || "" };
    var tr = document.createElement("tr"); c.el = tr;
    tr.innerHTML = '<td><input class="t-in bold cn" autocomplete="off" size="30" value="' + (c.charge ? T.esc(c.charge.label) : "") + '"></td><td><input class="t-in ce" size="6" value="' + (c.effect === "minus" ? "Minus" : "Add") + '"></td>' +
      '<td class="n"><input class="t-in num ca" value="' + c.amount + '"></td>';
    $("#s-crows").appendChild(tr); charges.push(c);
    var cn = $(".cn", tr), ce = $(".ce", tr), ca = $(".ca", tr);
    T.bindLookup(cn, "List of Charges", function () { return S.charges.map(function (m) { return { id: m.id, label: m.label, data: m }; }); }, function (it) { c.charge = it.data; cn.value = it.data.label; dirty = true; ce.focus(); schedule(); });
    cn.addEventListener("input", function () { c.charge = null; });
    cn.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !cn.value.trim() && !T.lookupMoved()) { e.preventDefault(); e.stopPropagation(); T.lookupClose(); $("#s-narr").focus(); }
    });
    ce.addEventListener("keydown", function (e) {
      var k = e.key.toLowerCase();
      if (k === "a" || k === "m") { e.preventDefault(); c.effect = k === "a" ? "add" : "minus"; ce.value = k === "a" ? "Add" : "Minus"; dirty = true; schedule(); }
      else if (k === "enter") { e.preventDefault(); e.stopPropagation(); ca.focus(); }
    });
    ca.addEventListener("input", function () { var v = ca.value.replace(/[^0-9.]/g, ""); if (v !== ca.value) ca.value = v; c.amount = ca.value; dirty = true; schedule(); });
    ca.addEventListener("keydown", function (e) {
      if (e.key !== "Enter") return; e.preventDefault(); e.stopPropagation();
      if (!(parseFloat(ca.value) > 0)) { T.message("Error", "Amount cannot be zero."); return; }
      addCharge({}); $(".cn", charges[charges.length - 1].el).focus();
    });
    [ce, ca].forEach(function (x) { x.addEventListener("focus", function () { x.select(); }); });
    return c;
  }
  function focusCharge(i, which) { var c = charges[i]; if (c) $(which === "name" ? ".cn" : ".ca", c.el).focus(); else $("#s-narr").focus(); }

  /* ---------- Preview (server) ---------- */
  function payload() {
    var rates = {}, discs = {};
    items.forEach(function (it) { rates[it.line.line_id] = it.rate; discs[it.line.line_id] = it.disc; });
    return {
      quotation: quote.id, challans: Object.keys(picked).filter(function (k) { return picked[k]; }), rates: rates, discounts: discs, date: dateIso, narration: $("#s-narr").value,
      dispatch: dispatchValues(), buyer: buyerValues(), sales_type: S.salesType,
      charges: charges.filter(function (c) { return c.charge && parseFloat(c.amount) > 0; }).map(function (c) { return { charge: c.charge.id, effect: c.effect, amount: c.amount }; })
    };
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(preview, 250); }
  function totalsReset() { $("#s-total").textContent = "0.00"; $("#s-tax").textContent = ""; $("#s-loss").textContent = ""; }
  function preview() {
    if (!quote || !items.length) { totalsReset(); return; }
    fetch(S.urls.preview, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(payload()) }) }).then(function (r) { return r.json(); }).then(function (res) {
      if (!res.success) { $("#s-loss").textContent = res.error; return; }
      res.lines.forEach(function (l) { items.forEach(function (it) { if (it.line.line_id === l.line) { $(".a", it.el).textContent = inr(l.net); $(".g", it.el).textContent = l.gst; } }); });     // GST % bill ki tareekh wala
      $("#s-tax").innerHTML = "Items " + inr(res.items_total) + (res.charges_net ? " &nbsp; Charges " + inr(res.charges_net) : "") + " &nbsp; " + res.gst.map(function (g) { return g.name + " " + inr(g.amount); }).join(" &nbsp; ");
      $("#s-total").textContent = inr(res.grand_total);
      $("#s-loss").textContent = res.loss.length ? "Below cost: " + res.loss.join(", ") + ". The Owner must approve this invoice before it is posted." : "";
    });
  }

  /* ---------- Accept / Quit ---------- */
  function accept() {
    if (busy) return;
    if (!quote || !items.length) { T.message("Error", "Choose the party, the order and at least one delivery note."); return; }
    var pl = payload(); if (!pl.challans.length) { T.message("Error", "Choose at least one delivery note."); return; }
    T.accept("Accept ?", function () {
      busy = true;
      fetch(S.urls.save, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(pl) }) })
        .then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
        .then(function (res) {
          busy = false;
          if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
          else T.message("Error", res.error || "Could not save.");
        }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
    });
  }
  function quit() { var b = T.back(); if (dirty) T.accept("Quit without saving?", function () { location.href = b; }); else location.href = b; }

  /* ---------- Start ---------- */
  $("#s-no").textContent = "No. " + S.next; showDate();
  var partyEl = $("#s-party"), orderEl = $("#s-order"), dateEl = $("#s-date");
  T.bindLookup(partyEl, "List of Parties", function () { return S.parties.map(function (p) { return { id: p.id, label: p.label, right: p.bal, data: p }; }); }, function (it) { setParty(it.data); });
  partyEl.addEventListener("input", function () { party = null; quote = null; clearItems(); });
  T.bindLookup(orderEl, "List of Orders", function () { return party ? party.quotations.map(function (q) { return { id: q.id, label: q.no, right: q.po || "", data: q }; }) : []; }, function (it) { setOrder(it.data); });
  [partyEl, orderEl].forEach(function (el) { el.addEventListener("keydown", function (e) { if (e.key === "Escape" && !document.querySelector(".lookup.open")) { e.preventDefault(); e.stopPropagation(); quit(); } }); });
  dateEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); commitDate(); partyEl.focus(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); quit(); }
  });
  dateEl.addEventListener("focus", function () { dateEl.select(); }); dateEl.addEventListener("blur", commitDate);
  $("#s-narr").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); quit(); }
  });
  $("#s-narr").addEventListener("input", function () { dirty = true; });
  // Items / charges ke input me Esc = quit
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && /INPUT|TEXTAREA/.test((e.target || {}).tagName || "") && !document.querySelector(".lookup.open") && !document.querySelector(".dlg-bg.open") && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); quit(); }
  }, true);
  T.keys["ctrl+a"] = accept; T.keys["f2"] = function () { dateEl.focus(); };
  T.keys["alt+l"] = function () {
    var it = items.indexOf(current) > -1 ? current : items[0];
    if (it) showRates(it); else T.message("Earlier rates", "Choose the party and the order first.");
  };
  var typeLink = document.getElementById("side-type");     // F8: voucher type dobara chunna (sirf jab ek se zyada type ho)
  if (typeLink) T.keys["f8"] = function () { location.href = typeLink.href; };
  T.dirty = function () { return dirty; };      // 7.4: Go To entry ke upar khule, entry na jaye
  T.keys["escape"] = quit;      // list band karne ke baad wala Esc bhi bhara hua data bina pooche na phenke
  // Daayi taraf se popup dobara kholo
  [["#side-dispatch", showDispatch], ["#side-party", showBuyer]].forEach(function (pair) {
    var link = $(pair[0]);
    if (link) link.addEventListener("click", function (e) {
      e.preventDefault();
      if (!quote) { T.message("Error", "Choose the party and the order first."); return; }
      pair[1](function () { $("#s-narr").focus(); });
    });
  });
  var sa = $("#side-accept");if (sa) sa.addEventListener("click", function (e) { e.preventDefault(); accept(); });
  partyEl.focus();
  if (S.preselect) {                              // Dispatch / Quotation se aaye: party + order pehle se
    var pp = S.parties.filter(function (p) { return p.id === S.preselect.party; })[0];
    if (pp) { setParty(pp); var qq = pp.quotations.filter(function (q) { return q.id === S.preselect.quote; })[0]; if (qq) setOrder(qq); }
  }
})();

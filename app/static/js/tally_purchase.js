/* tally_purchase.js — Tally Purchase Voucher (F9). Data window.PURCH (app/tally/purchase.py).
   Flow: Party -> Receipt Note (GRN, ya pehle ka Draft bill) -> Supplier Invoice No -> Rate / GST har lot ka -> Charges -> Narration -> Ctrl+A (seedha Posted).
   Total server ke /preview se (wahi calc_tax). Draft bill chunne par sab fields locked: Accept sirf use post karta hai. */
(function () {
  var P = window.PURCH, T = window.Tally;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var party = null, item = null, dateIso = P.today, dirty = false, busy = false, timer = null, lines = [], ch;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  function inr(n) { return Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function showDate() { var p = dateIso.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2]); $("#p-date").value = d.getDate() + "-" + MON[d.getMonth()] + "-" + d.getFullYear(); $("#p-day").textContent = DAYS[d.getDay()]; }
  function commitDate() {
    var iso = T.parseDate($("#p-date").value, P.today);
    if (iso && iso > P.today) { T.message("Error", "The voucher date cannot be in the future."); iso = null; }
    if (iso) { dateIso = iso; dirty = true; }
    showDate();
  }
  function taxById(id) { return P.taxes.filter(function (t) { return t.id === id; })[0] || null; }

  function reset() { item = null; lines = []; $("#p-rows").innerHTML = ""; ch.reset(); $("#p-item").value = ""; $("#p-right").textContent = ""; $("#p-sno").value = ""; $("#p-sno").readOnly = false; $("#p-note").textContent = ""; $("#p-total").textContent = "0.00"; $("#p-tax").textContent = ""; }
  function setParty(p) { party = p; $("#p-party").value = p.label; $("#p-bal").innerHTML = 'Current balance : <span class="red">' + p.bal + "</span>"; dirty = true; reset(); if (p.items.length === 1) setItem(p.items[0]); else $("#p-item").focus(); }
  function setItem(it) {
    item = it; $("#p-item").value = it.no; $("#p-right").textContent = it.right; dirty = true; lines = []; $("#p-rows").innerHTML = ""; ch.reset();
    if (it.draft) { dateIso = it.date; showDate(); $("#p-sno").value = it.vendor_invoice_no; $("#p-sno").readOnly = true; $("#p-note").textContent = "This bill was saved earlier as a draft. Accept will post it."; }
    else { $("#p-sno").readOnly = false; $("#p-note").textContent = "Quantity is the quantity received on the GRN (rejected goods included; they go back through a Debit Note)."; }
    it.lines.forEach(function (l) {
      var row = { l: l, rate: String(l.rate), tax: taxById(l.tax_id) }, tr = document.createElement("tr"); row.el = tr;
      tr.innerHTML = "<td><b>" + T.esc(l.material) + '</b></td><td class="v-sub">' + T.esc(l.lot) + '</td><td class="n">' + l.received + " " + T.esc(l.unit) + '</td><td class="n"><input class="t-in num r" value="' + row.rate + '"></td>' +
        '<td class="n"><input class="t-in g" size="6" value="' + (row.tax ? row.tax.label : "") + '" style="text-align:right"></td><td class="n a">-</td>';
      $("#p-rows").appendChild(tr); lines.push(row);
      var ri = $(".r", tr), gi = $(".g", tr);
      if (it.draft) { ri.readOnly = true; gi.readOnly = true; }
      ri.addEventListener("input", function () { var v = ri.value.replace(/[^0-9.]/g, ""); if (v !== ri.value) ri.value = v; row.rate = ri.value; dirty = true; schedule(); });
      ri.addEventListener("focus", function () { ri.select(); });
      ri.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); gi.focus(); } });
      if (!it.draft) T.bindLookup(gi, "List of GST rates", function () { return P.taxes.map(function (t) { return { id: t.id, label: t.label, data: t }; }); }, function (x) {
        row.tax = x.data; gi.value = x.data.label; dirty = true; schedule(); var k = lines.indexOf(row); if (k + 1 < lines.length) $(".r", lines[k + 1].el).focus(); else ch.first();
      });
      gi.addEventListener("input", function () { if (!it.draft) row.tax = null; });
    });
    if (it.draft) { it.charges.forEach(function (c) { ch.add({ charge: { id: c.charge, label: c.label }, effect: c.effect, amount: String(c.amount) }); }); }
    else if (lines.length) { ch.add({}); }
    schedule();
    if (it.draft) return;
    $("#p-sno").focus();
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(preview, 250); }
  function payload() {
    return { item: item.id, date: dateIso, supplier_no: $("#p-sno").value.trim(), narration: $("#p-narr").value, inter: item.inter,
      lines: lines.map(function (r) { return { id: r.l.id, qty: r.l.received, rate: r.rate, tax: r.tax ? r.tax.id : "", pct: r.tax ? r.tax.pct : "" }; }), charges: ch.value() };
  }
  function preview() {
    if (!item) return;
    fetch(P.urls.preview, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(payload()) }) }).then(function (r) { return r.json(); }).then(function (res) {
      if (!res.success) { $("#p-tax").textContent = res.error; return; }
      var k = 0; lines.forEach(function (r) { if (r.tax && r.rate !== "") { $(".a", r.el).textContent = inr(res.lines[k++]); } else $(".a", r.el).textContent = "-"; });
      $("#p-tax").innerHTML = "Items " + inr(res.items_total) + (res.charges_net ? " &nbsp; Charges " + inr(res.charges_net) : "") + " &nbsp; " + res.gst.map(function (g) { return g.name + " " + inr(g.amount); }).join(" &nbsp; ");
      $("#p-total").textContent = inr(res.grand_total);
    });
  }
  function accept() {
    if (busy) return;
    if (!item) { T.message("Error", "Choose the party and the receipt note first."); return; }
    if (!item.draft && !$("#p-sno").value.trim()) { T.message("Error", "Enter the supplier's invoice number."); $("#p-sno").focus(); return; }
    var pl = payload();
    T.accept("Accept ?", function () {
      busy = true;
      fetch(P.urls.save, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(pl) }) })
        .then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
        .then(function (res) {
          busy = false;
          if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
          else T.message("Error", res.error || "Could not save.");
        }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
    });
  }
  function quit() { var b = T.back(); if (dirty) T.accept("Quit without saving?", function () { location.href = b; }); else location.href = b; }

  ch = T.chargeRows({ body: $("#p-crows"), list: P.charges, onChange: function () { dirty = true; schedule(); }, onDone: function () { $("#p-narr").focus(); } });
  showDate();
  var partyEl = $("#p-party"), itemEl = $("#p-item"), dateEl = $("#p-date"), snoEl = $("#p-sno");
  T.bindLookup(partyEl, "List of Parties", function () { return P.parties.map(function (p) { return { id: p.id, label: p.label, right: p.bal, data: p }; }); }, function (it) { setParty(it.data); });
  partyEl.addEventListener("input", function () { party = null; reset(); });
  T.bindLookup(itemEl, "List of Receipt Notes", function () { return party ? party.items.map(function (i) { return { id: i.id, label: i.no, right: i.right, data: i }; }) : []; }, function (it) { setItem(it.data); });
  itemEl.addEventListener("input", function () { item = null; lines = []; $("#p-rows").innerHTML = ""; ch.reset(); });
  dateEl.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); commitDate(); partyEl.focus(); } });
  dateEl.addEventListener("focus", function () { dateEl.select(); }); dateEl.addEventListener("blur", commitDate);
  snoEl.addEventListener("input", function () { dirty = true; });
  snoEl.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (!snoEl.value.trim()) { T.message("Error", "Enter the supplier's invoice number."); return; } if (lines.length) $(".r", lines[0].el).focus(); } });
  $("#p-narr").addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); } });
  $("#p-narr").addEventListener("input", function () { dirty = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && /INPUT|TEXTAREA/.test((e.target || {}).tagName || "") && !document.querySelector(".lookup.open") && !document.querySelector(".dlg-bg.open") && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); quit(); }
  }, true);
  T.keys["ctrl+a"] = accept; T.keys["f2"] = function () { dateEl.focus(); };
  T.dirty = function () { return dirty; };      // 7.4: Go To entry ke upar khule, entry na jaye
  T.keys["escape"] = quit;      // list band karne ke baad wala Esc bhi bhara hua data bina pooche na phenke
  var sa = $("#side-accept"); if (sa) sa.addEventListener("click", function (e) { e.preventDefault(); accept(); });
  partyEl.focus();
})();
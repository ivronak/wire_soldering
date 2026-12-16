/* tally_debit.js — Tally Debit Note (purchase return). Data window.DEBIT (app/tally/purchase.py).
   Bill -> har lot ka passed / rejected qty jo wapas -> charges -> reason -> Ctrl+A. Total server ke /preview se. */
(function () {
  var D = window.DEBIT, T = window.Tally;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var inv = null, rows = [], dateIso = D.today, dirty = false, busy = false, timer = null, ch;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  function inr(n) { return Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function showDate() { var p = dateIso.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2]); $("#d-date").value = d.getDate() + "-" + MON[d.getMonth()] + "-" + d.getFullYear(); $("#d-day").textContent = DAYS[d.getDay()]; }
  function commitDate() {
    var iso = T.parseDate($("#d-date").value, D.today);
    if (iso && iso > D.today) { T.message("Error", "The voucher date cannot be in the future."); iso = null; }
    if (iso) { dateIso = iso; dirty = true; }
    showDate();
  }
  function setInvoice(i) {
    inv = i; $("#d-inv").value = i.label; $("#d-party").textContent = i.right + "  (Supplier inv. " + i.supplier_no + ", " + i.date + ")"; dirty = true; rows = []; $("#d-rows").innerHTML = ""; ch.reset();
    i.lines.forEach(function (l) {
      var r = { l: l, p: "", x: "" }, tr = document.createElement("tr"); r.el = tr;
      tr.innerHTML = "<td><b>" + T.esc(l.material) + '</b> <span class="v-sub">' + T.esc(l.lot) + '</span></td><td class="n">' + l.qty + " " + T.esc(l.unit) + '</td><td class="n">' + l.returnable_passed + " / " + l.returnable_rejected +
        '</td><td class="n"><input class="t-in num p"></td><td class="n"><input class="t-in num x"></td><td class="n">' + inr(l.rate) + '</td><td class="n">' + l.tax_percent + "</td>";
      $("#d-rows").appendChild(tr); rows.push(r);
      var p = $(".p", tr), x = $(".x", tr);
      [p, x].forEach(function (f) {
        f.addEventListener("input", function () { var v = f.value.replace(/[^0-9.]/g, ""); if (v !== f.value) f.value = v; r.p = p.value; r.x = x.value; dirty = true; schedule(); });
        f.addEventListener("focus", function () { f.select(); });
      });
      p.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); x.focus(); } });
      x.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return; e.preventDefault(); e.stopPropagation();
        var k = rows.indexOf(r); if (k + 1 < rows.length) $(".p", rows[k + 1].el).focus(); else ch.first();
      });
    });
    ch.add({});
    if (rows.length) setTimeout(function () { $(".p", rows[0].el).focus(); }, 0);       // pick wali Enter key khatam hone ke baad focus (warna agla field bhi kood jaata hai)
  }
  function payload() {
    var lines = {}; rows.forEach(function (r) { lines[r.l.id] = { passed: r.p, rejected: r.x, rate: r.l.rate, disc: r.l.discount, pct: r.l.tax_percent }; });
    return { invoice: inv.id, date: dateIso, reason: $("#d-narr").value, inter: inv.inter, lines: lines, charges: ch.value(), request: D.prefill && D.prefill.invoice === inv.id ? D.prefill.request : null };
  }
  function preview() {
    if (!inv) return;
    var pl = payload(); pl.lines = Object.keys(pl.lines).map(function (k) { return pl.lines[k]; });
    fetch(D.urls.preview, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(pl) }) }).then(function (r) { return r.json(); }).then(function (res) {
      if (!res.success) { $("#d-tax").textContent = res.error; return; }
      $("#d-tax").innerHTML = "Items " + inr(res.items_total) + (res.charges_net ? " &nbsp; Charges " + inr(res.charges_net) : "") + " &nbsp; " + res.gst.map(function (g) { return g.name + " " + inr(g.amount); }).join(" &nbsp; ");
      $("#d-total").textContent = inr(res.grand_total);
    });
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(preview, 250); }
  function accept() {
    if (busy) return;
    if (!inv) { T.message("Error", "Choose the original purchase bill first."); return; }
    T.accept("Accept ?", function () {
      busy = true;
      fetch(D.urls.save, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(payload()) }) })
        .then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
        .then(function (res) {
          busy = false;
          if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
          else T.message("Error", res.error || "Could not save.");
        }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
    });
  }
  function quit() { var b = T.back(); if (dirty) T.accept("Quit without saving?", function () { location.href = b; }); else location.href = b; }

  ch = T.chargeRows({ body: $("#d-crows"), list: D.charges, onChange: function () { dirty = true; schedule(); }, onDone: function () { $("#d-narr").focus(); } });
  showDate();
  var invEl = $("#d-inv"), dateEl = $("#d-date");
  T.bindLookup(invEl, "List of Purchase Bills", function () { return D.invoices.map(function (i) { return { id: i.id, label: i.label, right: i.right, data: i }; }); }, function (it) { setInvoice(it.data); });
  invEl.addEventListener("input", function () { inv = null; rows = []; $("#d-rows").innerHTML = ""; ch.reset(); });
  dateEl.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); commitDate(); invEl.focus(); } });
  dateEl.addEventListener("focus", function () { dateEl.select(); }); dateEl.addEventListener("blur", commitDate);
  $("#d-narr").addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); } });
  $("#d-narr").addEventListener("input", function () { dirty = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && /INPUT|TEXTAREA/.test((e.target || {}).tagName || "") && !document.querySelector(".lookup.open") && !document.querySelector(".dlg-bg.open") && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); quit(); }
  }, true);
  T.keys["ctrl+a"] = accept; T.keys["f2"] = function () { dateEl.focus(); };
  T.dirty = function () { return dirty; };      // 7.4: Go To entry ke upar khule, entry na jaye
  T.keys["escape"] = quit;      // list band karne ke baad wala Esc bhi bhara hua data bina pooche na phenke
  var sa = $("#side-accept"); if (sa) sa.addEventListener("click", function (e) { e.preventDefault(); accept(); });
  invEl.focus();
  // Store ki return request se khula: bill, qty aur reason pehle se bhar do (accountant badal sakta hai, charges jod sakta hai)
  if (D.prefill) {
    var asked = D.invoices.filter(function (i) { return i.id === D.prefill.invoice; })[0];
    if (!asked) T.message("Error", "Nothing is left to return on the bill of " + D.prefill.no + ". Reject the request.");
    else {
      setInvoice(asked); $("#d-narr").value = D.prefill.reason;
      rows.forEach(function (r) {
        var want = D.prefill.lines[r.l.id]; if (!want) return;
        r.p = want.passed; r.x = want.rejected; $(".p", r.el).value = r.p; $(".x", r.el).value = r.x;
      });
      schedule();
    }
  }
})();
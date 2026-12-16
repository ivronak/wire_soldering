/* tally_credit.js — Tally Credit Note (sales return). Data window.CREDIT (app/tally/sales.py). Invoice -> kitna wapas / kharab -> reason -> Ctrl+A.
   Total server ke /preview se (wahi calc_tax). */
(function () {
  var C = window.CREDIT, T = window.Tally;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var inv = null, rows = [], dateIso = C.today, dirty = false, busy = false, timer = null;
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  function inr(n) { return Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function showDate() { var p = dateIso.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2]); $("#c-date").value = d.getDate() + "-" + MON[d.getMonth()] + "-" + d.getFullYear(); $("#c-day").textContent = DAYS[d.getDay()]; }
  function commitDate() {
    var iso = T.parseDate($("#c-date").value, C.today);
    if (iso && iso > C.today) { T.message("Error", "The voucher date cannot be in the future."); iso = null; }
    if (iso) { dateIso = iso; dirty = true; }
    showDate();
  }
  function setInvoice(i) {
    inv = i; $("#c-inv").value = i.label; $("#c-party").textContent = i.right + "  (" + i.date + ")"; dirty = true; rows = []; $("#c-rows").innerHTML = "";
    i.lines.forEach(function (line) {
      var r = { line: line, qty: "", dmg: "" }, tr = document.createElement("tr"); r.el = tr;
      tr.innerHTML = '<td><b>' + T.esc(line.product) + '</b></td><td class="n">' + line.qty + " " + T.esc(line.unit) + '</td><td class="n">' + line.left + '</td><td class="n"><input class="t-in num q"></td><td class="n"><input class="t-in num g"></td><td class="n">' + inr(line.rate) + '</td><td class="n">' + line.gst + "</td>";
      $("#c-rows").appendChild(tr); rows.push(r);
      var q = $(".q", tr), g = $(".g", tr);
      [q, g].forEach(function (x) {
        x.addEventListener("input", function () { var v = x.value.replace(/[^0-9.]/g, ""); if (v !== x.value) x.value = v; r.qty = q.value; r.dmg = g.value; dirty = true; schedule(); });
        x.addEventListener("focus", function () { x.select(); });
      });
      q.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); g.focus(); } });
      g.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return; e.preventDefault(); e.stopPropagation();
        var k = rows.indexOf(r); if (k + 1 < rows.length) $(".q", rows[k + 1].el).focus(); else $("#c-narr").focus();
      });
    });
    if (rows.length) setTimeout(function () { $(".q", rows[0].el).focus(); }, 0);       // pick wali Enter key khatam hone ke baad focus
  }
  function payload() {
    var lines = {}; rows.forEach(function (r) { lines[r.line.id] = { qty: r.qty, damaged: r.dmg }; });
    return { invoice: inv.id, date: dateIso, reason: $("#c-narr").value, lines: lines, request: C.prefill && C.prefill.invoice === inv.id ? C.prefill.request : null };
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(preview, 250); }
  function preview() {
    if (!inv) return;
    fetch(C.urls.preview, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(payload()) }) }).then(function (r) { return r.json(); }).then(function (res) {
      if (!res.success) { $("#c-tax").textContent = res.error; return; }
      $("#c-tax").innerHTML = "Items " + inr(res.items_total) + " &nbsp; " + res.gst.map(function (g) { return g.name + " " + inr(g.amount); }).join(" &nbsp; ");
      $("#c-total").textContent = inr(res.grand_total);
    });
  }
  function accept() {
    if (busy) return;
    if (!inv) { T.message("Error", "Choose the original invoice first."); return; }
    T.accept("Accept ?", function () {
      busy = true;
      fetch(C.urls.save, { method: "POST", body: new URLSearchParams({ payload: JSON.stringify(payload()) }) })
        .then(function (r) { return r.json().catch(function () { return { success: false, error: "Unexpected response from the server." }; }); })
        .then(function (res) {
          busy = false;
          if (res.success) { dirty = false; location.href = res.redirect + (res.redirect.indexOf("?") > -1 ? "&" : "?") + "msg=" + encodeURIComponent(res.message); }
          else T.message("Error", res.error || "Could not save.");
        }).catch(function () { busy = false; T.message("Error", "Could not reach the server."); });
    });
  }
  function quit() { var b = T.back(); if (dirty) T.accept("Quit without saving?", function () { location.href = b; }); else location.href = b; }

  showDate();
  var invEl = $("#c-inv"), dateEl = $("#c-date");
  T.bindLookup(invEl, "List of Invoices", function () { return C.invoices.map(function (i) { return { id: i.id, label: i.label, right: i.right, data: i }; }); }, function (it) { setInvoice(it.data); });
  invEl.addEventListener("input", function () { inv = null; rows = []; $("#c-rows").innerHTML = ""; });
  dateEl.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); commitDate(); invEl.focus(); } });
  dateEl.addEventListener("focus", function () { dateEl.select(); }); dateEl.addEventListener("blur", commitDate);
  $("#c-narr").addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); accept(); } });
  $("#c-narr").addEventListener("input", function () { dirty = true; });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && /INPUT|TEXTAREA/.test((e.target || {}).tagName || "") && !document.querySelector(".lookup.open") && !document.querySelector(".dlg-bg.open") && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); quit(); }
  }, true);
  T.keys["ctrl+a"] = accept; T.keys["f2"] = function () { dateEl.focus(); };
  T.dirty = function () { return dirty; };      // 7.4: Go To entry ke upar khule, entry na jaye
  T.keys["escape"] = quit;      // list band karne ke baad wala Esc bhi bhara hua data bina pooche na phenke
  var sa = $("#side-accept"); if (sa) sa.addEventListener("click", function (e) { e.preventDefault(); accept(); });
  invEl.focus();
  // Store ki return request se khula: invoice, qty aur reason pehle se bhar do (accountant badal sakta hai)
  if (C.prefill) {
    var asked = C.invoices.filter(function (i) { return i.id === C.prefill.invoice; })[0];
    if (!asked) T.message("Error", "Nothing is left to return on the invoice of " + C.prefill.no + ". Reject the request.");
    else {
      setInvoice(asked); $("#c-narr").value = C.prefill.reason;
      rows.forEach(function (r) {
        var want = C.prefill.lines[r.line.id]; if (!want) return;
        r.qty = want.qty; r.dmg = want.damaged; $(".q", r.el).value = r.qty; $(".g", r.el).value = r.dmg;
      });
      schedule();
    }
  }
})();
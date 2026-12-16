/* tally_charges.js — Purchase voucher / Debit note ke "Charges (optional)" rows (Charges Master se). Sales voucher apna alag (purana) code use karta hai.
   T.chargeRows({body: <tbody>, list: [{id,label}], onChange: fn, onDone: fn}) -> {value(), add(init), first()}.
   Row: charge naam (lookup) -> Add/Minus (A / M key) -> amount -> Enter nayi row; khaali naam par Enter = onDone (agle field par). */
(function () {
  var T = window.Tally;
  T.chargeRows = function (o) {
    var rows = [];
    function add(init) {
      init = init || {};
      var c = { charge: init.charge || null, effect: init.effect || "add", amount: init.amount || "" };
      var tr = document.createElement("tr"); c.el = tr;
      tr.innerHTML = '<td><input class="t-in bold cn" autocomplete="off" size="30" value="' + (c.charge ? T.esc(c.charge.label) : "") + '"></td><td><input class="t-in ce" size="6" value="' + (c.effect === "minus" ? "Minus" : "Add") + '"></td>' +
        '<td class="n"><input class="t-in num ca" value="' + c.amount + '"></td>';
      o.body.appendChild(tr); rows.push(c);
      var cn = tr.querySelector(".cn"), ce = tr.querySelector(".ce"), ca = tr.querySelector(".ca");
      T.bindLookup(cn, "List of Charges", function () { return o.list.map(function (m) { return { id: m.id, label: m.label, data: m }; }); }, function (it) { c.charge = it.data; cn.value = it.data.label; ce.focus(); o.onChange(); });
      cn.addEventListener("input", function () { c.charge = null; });
      cn.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !cn.value.trim() && !T.lookupMoved()) { e.preventDefault(); e.stopPropagation(); T.lookupClose(); o.onDone(); }
      });
      ce.addEventListener("keydown", function (e) {
        var k = e.key.toLowerCase();
        if (k === "a" || k === "m") { e.preventDefault(); c.effect = k === "a" ? "add" : "minus"; ce.value = k === "a" ? "Add" : "Minus"; o.onChange(); }
        else if (k === "enter") { e.preventDefault(); e.stopPropagation(); ca.focus(); }
      });
      ca.addEventListener("input", function () { var v = ca.value.replace(/[^0-9.]/g, ""); if (v !== ca.value) ca.value = v; c.amount = ca.value; o.onChange(); });
      ca.addEventListener("keydown", function (e) {
        if (e.key !== "Enter") return; e.preventDefault(); e.stopPropagation();
        if (!(parseFloat(ca.value) > 0)) { T.message("Error", "Amount cannot be zero."); return; }
        add(); rows[rows.length - 1].el.querySelector(".cn").focus();
      });
      [ce, ca].forEach(function (x) { x.addEventListener("focus", function () { x.select(); }); });
      return c;
    }
    return {
      add: add,
      first: function () { if (!rows.length) add(); rows[0].el.querySelector(".cn").focus(); },
      reset: function () { rows = []; o.body.innerHTML = ""; },
      value: function () { return rows.filter(function (c) { return c.charge && parseFloat(c.amount) > 0; }).map(function (c) { return { charge: c.charge.id, effect: c.effect, amount: c.amount }; }); }
    };
  };
})();
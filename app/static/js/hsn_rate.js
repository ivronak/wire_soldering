// 3.7: HSN code likhte hi GST rate apne aap chunna (Product aur Raw material form).
// map = {list: {hsn: taxRateId}, items: {hsn: taxRateId}} server se aata hai (app/accounts/hsn.py).
function wireHsnRate(hsnId, selectId, noteId, map) {
  var hsn = document.getElementById(hsnId);
  var select = document.getElementById(selectId);
  var note = document.getElementById(noteId);
  if (!hsn || !select || !note) return;
  var before = null;   // apne aap badalne se pehle jo rate chuna tha

  function find(code) {
    var sizes = [8, 6, 4];   // sabse lambi milti line pehle
    for (var i = 0; i < sizes.length; i++) {
      var part = code.slice(0, sizes[i]);
      if (code.length >= sizes[i] && map.list[part]) return { id: map.list[part], from: "your HSN list (" + part + ")" };
    }
    if (map.items[code]) return { id: map.items[code], from: "other items with HSN " + code };
    return null;
  }
  function reset() { before = null; note.textContent = ""; }

  hsn.addEventListener("input", function () {
    // Jis product ka rate tareekh se set hai (3.6), uska rate yahan se nahi badalta
    if (hsn.dataset.dated === "1") { note.textContent = "The GST rate of this product is set by date, so the HSN code does not change it."; return; }
    var found = find(hsn.value.replace(/\s/g, ""));
    if (found) {
      if (before === null) before = select.value;
      select.value = String(found.id);
      note.textContent = "Tax rate picked from " + found.from + ". You can change it.";
    } else {
      if (before !== null) select.value = before;
      reset();
    }
  });
  select.addEventListener("change", reset);     // user ne khud chuna
  hsn.form.addEventListener("reset", function () { hsn.dataset.dated = ""; reset(); });
}

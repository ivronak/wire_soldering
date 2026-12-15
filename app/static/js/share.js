/* share.js — 6.4: Tally jaisa Share (Alt+M). Vanilla JS, koi library nahi.
   Share.open(info): info = {email, phone, subject, message, excel, pdf_url} (server se, app/tally/share.py).
   Ye sirf user ka apna mail app ya WhatsApp kholta hai; Send user khud dabata hai. File haath se jodni padti hai.
   Tally view aur Tax Invoice ke print page, dono par chalta hai, isliye apna CSS saath rakhta hai. */
(function () {
  var box = null;
  var Share = (window.Share = {});

  var CSS =
    "dialog.share{width:460px;max-width:calc(100vw - 32px);padding:0;border:1px solid #0B5BEF;box-shadow:0 8px 30px rgba(11,18,32,.35);background:#fff;color:#0B1220;font:13px/1.4 'IBM Plex Sans',Arial,sans-serif;text-align:left}" +
    "dialog.share::backdrop{background:rgba(11,18,32,.25)}" +
    "dialog.share h2{margin:0;padding:4px 10px;background:#0B5BEF;color:#fff;font-size:13px;font-weight:600}" +
    "dialog.share .body{padding:12px 14px;display:grid;gap:8px}" +
    "dialog.share label{display:grid;gap:2px;color:#475266;font-size:12px}" +
    "dialog.share input,dialog.share textarea{width:100%;box-sizing:border-box;border:1px solid #C7D0DE;padding:5px 7px;font:13px/1.4 inherit;font-family:inherit;color:#0B1220;background:#fff}" +
    "dialog.share input:focus,dialog.share textarea:focus,dialog.share button:focus-visible{outline:2px solid #0B5BEF;outline-offset:1px}" +
    "dialog.share .hint{margin:0;color:#475266;font-size:12px}" +
    "dialog.share .err{margin:0;color:#B42318;font-size:12px}" +
    "dialog.share .row{display:flex;flex-wrap:wrap;gap:8px}" +
    "dialog.share button{border:1px solid #C7D0DE;background:#fff;color:#0B1220;padding:5px 12px;cursor:pointer;font:inherit}" +
    "dialog.share button.main{background:#0B5BEF;border-color:#0B5BEF;color:#fff}" +
    "@media print{dialog.share{display:none}}";

  // Test ya koi aur tareeka chahiye to isko badal sakte hain
  Share.openUrl = function (url) {
    if (url.indexOf("mailto:") === 0) location.href = url; else window.open(url, "_blank", "noopener");
  };

  // "98250 12345" -> "919825012345"; kai number ho to pehla. Khaali = "" (WhatsApp me contact khud chunte hain), galat = null
  Share.number = function (text) {
    var first = String(text || "").split(/[\/,;|]/)[0].replace(/\D/g, "");
    if (!first) return String(text || "").trim() ? null : "";
    if (first.length === 11 && first.charAt(0) === "0") first = first.slice(1);
    if (first.length === 10) return "91" + first;
    return first.length >= 11 && first.length <= 15 ? first : null;
  };

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    for (var key in attrs || {}) node.setAttribute(key, attrs[key]);
    if (text) node.textContent = text;
    return node;
  }

  Share.close = function () {
    if (!box) return;
    var node = box; box = null;
    if (node.open) node.close();
    node.remove();
  };

  Share.open = function (info) {
    if (box) return;
    if (!document.getElementById("share-css")) document.head.appendChild(el("style", { id: "share-css" }, CSS));
    box = el("dialog", { "class": "share", "aria-label": "E-mail / WhatsApp" });
    box.appendChild(el("h2", {}, "E-mail / WhatsApp"));
    var body = el("div", { "class": "body" });
    box.appendChild(body);

    function field(label, tag, attrs, value) {
      var wrap = el("label", {}, label), input = el(tag, attrs);
      input.value = value || "";
      wrap.appendChild(input);
      body.appendChild(wrap);
      return input;
    }
    var email = field("E-mail to", "input", { type: "text", id: "share-email", autocomplete: "off" }, info.email);
    var phone = field("WhatsApp number", "input", { type: "text", id: "share-phone", autocomplete: "off", inputmode: "tel" }, info.phone);
    var subject = field("Subject (e-mail only)", "input", { type: "text", id: "share-subject", autocomplete: "off" }, info.subject);
    var message = field("Message", "textarea", { id: "share-message", rows: "8" }, info.message);
    body.appendChild(el("p", { "class": "hint" }, "The file is not attached automatically. Save it first, then attach it in your mail or WhatsApp."));
    var error = el("p", { "class": "err", role: "alert" });
    body.appendChild(error);

    var row = el("div", { "class": "row" });
    body.appendChild(row);
    function button(label, onClick, main) {
      var b = el("button", { type: "button" }, label);
      if (main) b.className = "main";
      b.addEventListener("click", onClick);
      row.appendChild(b);
      return b;
    }
    function sendMail() {
      var to = encodeURIComponent(email.value.trim()).replace(/%40/g, "@").replace(/%2C/g, ",");
      Share.openUrl("mailto:" + to + "?subject=" + encodeURIComponent(subject.value) + "&body=" + encodeURIComponent(message.value.replace(/\r?\n/g, "\r\n")));
    }
    function sendWhatsApp() {
      var number = Share.number(phone.value);
      if (number === null) { error.textContent = "Enter a 10-digit mobile number, or leave it blank to pick the contact in WhatsApp."; phone.focus(); return; }
      error.textContent = "";
      Share.openUrl("https://wa.me/" + number + "?text=" + encodeURIComponent(message.value));
    }
    button("Open e-mail (Ctrl+M)", sendMail, true);
    button("Open WhatsApp", sendWhatsApp, true);
    // PDF: kisi aur page se save hota hai (pdf_url) to wahan jao, warna isi page ka print ("Save as PDF")
    button("Save PDF", function () {
      if (info.pdf_url) { location.href = info.pdf_url; return; }
      Share.close();
      setTimeout(function () { window.print(); }, 50);
    });
    if (info.excel) button("Save Excel", function () {
      var url = new URL(location.href); url.searchParams.set("export", "xlsx"); location.href = url.toString();
    });
    button("Close", Share.close);
    box.share = { sendMail: sendMail };
    box.addEventListener("close", Share.close);       // Esc
    document.body.appendChild(box);
    box.showModal();
    (email.value ? message : email).focus();
  };

  // Dabba khula ho to page ke shortcuts (Esc = peeche, Alt+P...) band. Capture window par, taaki tally.js se pehle chale.
  // preventDefault nahi: typing, Tab, button par Enter aur dialog ka Esc apne aap chalte hain.
  window.addEventListener("keydown", function (e) {
    if (!box) return;
    e.stopImmediatePropagation();
    if (e.ctrlKey && !e.altKey && e.key.toLowerCase() === "m") { e.preventDefault(); box.share.sendMail(); }
  }, true);
})();

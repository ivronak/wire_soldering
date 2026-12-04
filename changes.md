# changes.md — Client Meeting 3 (01-12-2026): kya badalna hai

Source: `C:\Users\Administrator\Downloads\01_12_26_meeting_gujarati_transcript_and_changes.md` (82 min meeting).
Is file me har point ki detail hai. Chhota checklist artifact me hai (sirf titles + checkbox).
Rule (user ka faisla 2 Dec): **pehle chhote-mote changes, Tally-style Accounting baad me alag se decide.**
Abhi tak kuch bana nahi hai. Part 2 ka rule: user khud type karega, AI sikhayega (CLAUDE.md §0A).

---

## 0. Order (mera suggestion)

| Round | Kya | Points |
|---|---|---|
| 1 — chhote | Label, filter, alert jaise chhote kaam | 5a, 6, 11, 13b |
| 2 — medium | Naya screen / naya table wale kaam | 1, 2, 3, 5b, 7, 8, 9, 13a |
| 3 — bade | Flow badalne wale kaam | 4, 10, 12 |
| Baad me | **14 — Tally-style Accounting** (sabse bada, alag plan) | 14 |

Size meri andaza hai, code padhne ke baad badal sakti hai.

---

## 1. QC Lab TC aur Performance Report

**Client ne kya kaha**
- Melting me "Need Correction" karte hi machine dobara start hoti hai. Ye **extra time** hai. Batch poora hone par kul kitna time laga, uska hisaab aana chahiye.
- Isi se **Performance Report** nikle: ek order itne time me khatam hona chahiye tha, is operator ne zyada kyun liya.
- Lab TC test me **Pass par certificate upload zaroori** (Need Correction me zaroori nahi).
- Test karte waqt client ki asli file upload mat karna, dummy file banao.

**Kya banana hai**
- Need Correction ka alag extra time record karna + batch ka total time.
- Master Dashboard (Admin) me **Performance Sheet**: order, expected time, actual time, extra time, us waqt kaun in-charge/operator tha. **Naam ke hisaab se filter** (mahine me kiska kaam sudhra/bigda).

**App me abhi kya hai (code me dekha)**
- TC upload Pass par **pehle se zaroori hai**: `app/routing/routes.py` me TC ke bina Pass save nahi hota ("Upload the test certificate (TC)…"). To ye hissa ho chuka hai, sirf dobara test karna hai.
- Extra time aur Performance Sheet abhi nahi hain.

---

## 2. Stages ke beech "Hot Metal waiting" alert + machine UI

**Client ne kya kaha**
- Melting approve ho gayi, par agla stage kisi ne shuru nahi kiya. Garam maal thanda ho jaye to gattha ban jata hai (channel process).
- Kitni der se ruka hai, ye dikhna chahiye.

**Kya banana hai**
- Dashboard par live alert: "Production 1 ka Hot Metal X minute se waiting me hai."
- Machine section ke hisaab se rang wala UI aur icons (dekhne me clear).

---

## 3. Review Stock (alag screen)

**Client ne kya kaha**
- QC me 115 piece me se 100 OK (Approved) aur 15 **Review (Hold)**.
- 100 OK seedha warehouse stock me. 15 Review ka **alag bar / screen "Review Stock"**.
- Maan lo 10-15 order ka mila kar 500 KG Review me pada hai, to owner ko dashboard par dikhe aur wo bole "aaj naya production 200 KG kam karo, pehle ye clear karo".
- Review stock ke 3 raste: dobara check karke OK, chhote spool me divert, ya melting me re-cycle.

**Kya banana hai**
- Output ko Approved / Review / Rejected me baantna.
- Review Stock screen: kul KG aur piece, order-wise, aur upar likhe 3 actions.

**Check karna hai:** `production_output` ke templates me review/hold ka kuch hissa hai; alag Review Stock screen nahi mili.

---

## 4. Packaging ko Production se hata kar Dispatch me daalna

**Client ne kya kaha**
- 1 box me 25 piece, 115 piece bane to 5th box adhura. **Packaging stage Production se hata do.**
- 115 loose piece seedha warehouse stock me. Packing tab ho jab **Dispatch** ho (100 bhejo aur 15 stock me, ya 125 bhejo aur 10 stock se lo).
- Saari items ke liye **ek hi standard 20 KG ka corrugated box**.

**Kya banana hai**
- Production routing se Packaging stage hatana; Record Output ke baad maal Rack me.
- Box ginti (20 KG) aur Packing List Dispatch ke waqt.

**Check karna hai:** code me Packaging ka alag logic nahi mila (sirf "other materials / extra RM" lines). Stage ka naam routing master (database) me ho sakta hai. Production output me box count ka hisaab hai, wo Dispatch me jayega.

---

## 5. Scrap ka Unit + Operator-wise waste filter

**5a. Scrap ke saath unit (chhota)**
- Record Output me scrap `3` likha hai to saath me likha aaye **`3 KG`** ya **`3 Pcs`**. Melting/Casting ka scrap hamesha **KG** me.
- Design (2 Dec): stage-wise scrap list (har stage apne unit ke saath) + Good / Rework / Scrap / Loss par unit label.
  - [x] L1 — Recorded cards par unit label (Jinja, user ne type kiya, 3 Dec).
  - [x] L2 — Flask: `scrap_stages` list (AI ne likha, owner ne bola "tum likh do", 4 Dec) — `production_output/routes.py` → `scrap_stage_rows()`.
  - [x] Frontend: drawer form ke label par unit tag (AI, 3 Dec).
  - [x] Frontend: drawer me stage-wise scrap list (AI, 4 Dec) — "Scrap by stage" table: stage, KG, PCS ke barabar, type. Flux jaisa side stage apni unit me, totals me nahi.
  - [x] Ready card ki "was scrap" line me unit (user, Jinja — commit `8edbafe`).

**5b. Operator / Supervisor filter**
- Consumption Variation report me operator/supervisor ke hisaab se filter, taaki pata chale kiske haath me material zyada waste hota hai.

---

## 6. Purchase Rate Jump Alert + Order Cost rang

**Client ne kya kaha**
- Naya PO banate waqt rate pichhle 3 order ke average se **20%+ zyada** ho (jaise 17-18 ke baad seedha 35) to turant alert.
- Order ki material cost ₹23,000 ke andar to **Green**, upar jaye to **Red**.

**Kya banana hai**
- PO form par alert (pichhle 3 order ka average nikal kar).
- Production output me Actual cost vs Estimated cost: zyada = Red, kam/barabar = Green.
- Pooch lena: ₹23,000 fixed limit hai ya order ki estimated cost hi limit hai.

---

## 7. Fixed Cost ki category-wise baant + Cost Increase alert

**Client ne kya kaha**
- Ek ₹60,000 ke dabbe ki jagah categories: **Rent, Salary, Light Bill, Office Misc, Petrol/Diesel, Extra/Breakdown**.
- Har mahine pichhle mahine ki categories apne aap aayein (carry forward) taaki naya aadmi judne ya light bill ₹4,000 ki jagah ₹3,800 aane par turant edit karke Finalize kar sakein.
- Agar pichhle mahine per-KG cost ₹20-30 badh gayi to **main dashboard aur Sales screen par highlight**: "pichhle mahine cost ₹30/KG badhi, naye quotation me jodo."

**Kya banana hai**
- Category rows (naya table + migration), carry forward, edit aur Finalize.
- Cost increase banner (dashboard + Sales).

**App me abhi kya hai:** `FixedCostPeriod` aur `FixedCostMonth` (ek lump-sum rakam). Approx se Finalize wala flow pehle se dikhaya gaya tha.

---

## 8. Live Quotation Cost Calculator (alag)

- Accounting aur stock par **koi asar nahi**. Aaj ke Tin/Lead ke bazaar bhav daalte hi aaj ki product cost nikle, taaki quotation de sakein.

---

## 9. Quotation / Sales: Cascading product chunna + Below-Cost Lock

**Cascading selector**
- Lamba product list nahi. Production ki tarah ek ke baad ek box: `Category` → `Alloy` → `Thickness` → `Flux` → `Spool`. Ek chuno tab agla khule.
- Customer ke quotation me andar ka Product Code mat dikhao.

**Below-Cost Quotation Lock**
- Salesperson aaj ki cost (jaise ₹6,000) se kam rate (₹5,800) daale to **quotation ban hi na paye**. Sirf **Owner approve** kare. Salesperson ko plus-minus dikhe.

**App me abhi kya hai:** Invoice par below-cost lock pehle se dikhaya gaya ("Rate is below cost — will not be posted until Owner approves"). Quotation par naya hai.

---

## 10. Dispatch: ek screen se saare documents + Sticker par symbol

**Flow jo client ne bataya**
1. **Dispatch approval:** maal ready (100 OK + 15 Review). Salesperson, Accountant ya Owner me se koi ek tay kare: 100 bhejna ya 125; gaadi aur payment OK.
2. **Plant packing:** approval ke baad plant wala box pack karke loading ke liye aage laye.
3. **Account billing (All-in-One):** accountant **ek hi entry** se *Delivery Challan, Tax Invoice (e-Invoice + e-Way Bill), Packing List, Transport Bilty, TC Reports* sab banaye. **Checkbox**: kaunsa print, kaunsa mail/WhatsApp, kaunsa courier me (har baar driver ke saath TC nahi jati).
- Dispatch me kisi bhi batch se (zarurat par doosre stock se) quantity le sakte hain, transporter aur gaadi number daal kar challan.

**Sticker:** 20 KG box ke sticker par product ke saath **black-and-white symbol** (Solder Wire = wire, Bar = bar, Powder = powder).

**App me abhi kya hai:** `DeliveryChallan` aur Invoice alag bane hain. Packing List, Bilty aur e-Way ka haal dekhna hai. Pooch lena: e-Invoice / e-Way asli API se ya sirf format.

---

## 11. Receivables safai (chhota)

- `Not Yet Due` ke baad **ek hi column `Due Amount`** aur upar **Date Range filter**.

---

## 12. QR / Barcode aur Label printing (3 jagah)

1. **Raw Material Inward:** Tin/Lead aaye aur Inward QC ho to batch-wise barcode sticker (abhi batch par 1 sticker, baad me multi-packet option).
2. **Spooling:** jitne spool bane utne sticker (batch + product detail + barcode).
3. **Box / Dispatch Label:** box par sticker (product ka B&W logo ke saath).

---

## 13. Admin: User Performance, Alert switch, chart timeframe, shortcuts

**13a. User-wise Performance page (Admin):** har entry ke peeche `Created By` track hota hai (25 Nov se). Uske hisaab se user-wise page.
(Purane documents me `Created By` khaali hai, wo count me nahi aayenge.)

**13b. Chhote kaam**
- Top bar me **Alert / Lock switch** (owner zarurat par temporary on/off). Pooch lena: ye kaunse alert/lock band karta hai.
- Graph me timeframe (`1m`, `15m`).
- Tally jaise **keyboard shortcuts** (accountant jaldi entry kare); ye Accounting ke saath hi karna theek rahega.

---

## 14. ⭐ MAIN POINT: Accounting poora Tally jaisa

**Client ne kya kaha (66:45 ke aas-paas)**
- Abhi ka Receipt/Payment system mushkil lagta hai. Unke yahan bank statement ya cash book haath me lekar **seedhi entry** karne ki aadat hai: Cash ya Bank chuno, party, Credit/Debit, rakam, aur Ledger + Balance Sheet update.
- **Bazaar ke 80% accountant Tally** use karte hain. Accountant badle to naye aadmi ko Tally aata hi hoga. Isliye **poora Accounting module Tally ke flow aur format jaisa**.
- Data 100% sahi hai, bas **Tally ke format me** rakhna hai: ek hi window me ek taraf Credit, ek taraf Debit, neeche Net Profit.

**Meeting me tay hua:** abhi ke code ka **git backup alag branch me**, phir Tally-style flow banana, UI/video accountant ko dikha kar **approve** karwana.

**Abhi app me kya hai (dekha):** `ChartOfAccountsGroup`, `Ledger`, `Voucher`, `VoucherEntry`, plus Vendor Payment, Payables, Day Book, Ledger Statement, Trial Balance, P&L (A1-A7).

**Banane se pehle ke sawal (client/accountant se):**
- Kaunse voucher types chahiye (Receipt, Payment, Contra, Journal, Sales, Purchase, Credit Note, Debit Note)?
- Entry ka Tally jaisa form (Dr/Cr, particulars, narration)?
- Tally se data import/export chahiye ya sirf dikhne me same?
- Month badalne par GST Credit Note kaise (accountant ke saath baith kar tay hoga).

**Plan (abhi nahi shuru):** (1) backup branch (2) Tally ke screens ki list + mockup (3) accountant se approve (4) uske baad hi code.

---

## 15. Meeting me dikhaya gaya (naya kaam nahi, bas dobara check)

Ingot billet fixed weight aur count (100 KG = 20 billet, auto scrap, scrap type, photo proof) • Spooling math (110 issue / 115 bane, per-spool gram, reason) • Consumption Variation • Estimated cost (₹203 per unit) • Fixed cost Approx → Finalize • Invoice below-cost lock • Sales Return + Credit Note (₹10,000 + ₹1,800 GST) • Receivables aging, Receive Payment, Customer Ledger • Users & Roles page-wise permission.
Client ne in par "perfect / mast hai" kaha.

---

## 16. Tracker (kaam ho to yahan tick)

Checklist artifact me tick karo. Har point ke baad `tracker.md` Current Focus aur `memory.md` update (CLAUDE.md §3).

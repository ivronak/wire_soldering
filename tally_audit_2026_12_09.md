# Tally-replica: Sales + Accounts audit (9 Dec 2026) — DRAFT, user ke saath discuss ke baad hi kuch build

**User ka faisla (9 Dec):** Client ka sakht kehna hai ki unke yahan ka employee Tally ka aadi hoga. Isliye Accounting (aur Sales) ka **UI, UX, format, functionality, flow — sab kuch exact Tally jaisa** hona chahiye. Aisa lage ki wo Tally me hi kaam kar raha hai. Custom format nahi chalega.

**Backup:** abhi ka Sales + Accounts code branch `old-sales-accounts-module` me push hai (commit `ede6eac`, main ke barabar). Naya kaam main par; purana wapas chahiye to wahi branch.

**Tally ke baare me jo web research se mila:** `memory.md` / chat me (Tally help pages). Jo verify nahi hua, wo neeche "verify" likha hai. Har step banane se pehle **asli Tally se verify** hoga (user / accountant ke saath).

---

## 1. Abhi kya bana hai (code se dekha)

| Hissa | Size | Haal |
|---|---|---|
| `app/accounts` | 13 py (808 line) + 10 html (462 line) | Chart, Vouchers (list / view / new / reverse), Ledger statement, Reports (Day book, Cash book, Trial balance, P&L, Balance sheet) |
| Sales: quotations, dispatch, sales_invoices, receipts, sales_returns, aging, customer_statement, sales_profit | ~2,270 py + ~3,040 html line | Quotation -> Challan -> Invoice -> Receipt -> Return, Receivables aging, Statement, Profit |
| Purchase side: purchase_orders, grns, purchase_invoices, purchase_returns, vendor_payments, payables | ~1,770 py + ~4,330 html line | PO -> GRN -> Inward QC -> Bill -> Return, Vendor payment, Payables |
| DB abhi (local) | 10 voucher, 25 entries, 29 ledger, 16 group | Demo data |

**Tables:** `chart_of_accounts_groups` (tree, `classification`), `ledgers` (opening, `current_balance`, system_key), `vouchers` (no., type, date, narration, source_type / source_id, status Posted / Reversed), `voucher_entries` (ledger, Dr / Cr, amount; update / delete par listener rokta hai).

**Voucher types abhi:** Sales, Receipt, Payment, Purchase, Journal, Contra, Credit note, Debit note, Opening. Manual entry sirf Payment / Receipt / Journal / Contra ki.

**Auto-posting:** Sales invoice, Receipt, Sales return, Purchase bill, Purchase return, Vendor payment, Fixed cost journal — sab `app/accounts/autopost.py` jaisi ek jagah se voucher banate hain. Cancel = ulta voucher.

## 2. Audit: Tally se kahan mel nahi khata (sabse zaroori)

### A. Data / engine
1. **Invoice voucher nahi, alag document hai.** Tally me Sales voucher me hi party, item (stock item, qty, rate, godown), GST ledger, sab ek hi voucher me hota hai. Hamare yahan `SalesInvoice` (+ lines) alag table hai aur `Voucher` uska sirf Dr/Cr shadow hai. Tally jaisa **item-wise voucher** chahiye to ya voucher ke andar item lines (inventory allocation) jodni padengi, ya SalesInvoice ko hi voucher ki tarah dikhana padega.
2. **Voucher edit nahi hota.** Hamare yahan sirf reverse. Tally me accountant voucher ko **Alter** karta hai (Alt+E ya Enter) aur edit log banta hai. Tally ka **Cancel** (voucher number bacha rehta hai) aur **Delete** alag hain. Yahan bada decision: CLAUDE.md "no hard delete" ka niyam Tally ke Alter ke saath kaise chale (edit-log wala alter + audit trail).
3. **Voucher numbering:** hamare `SV-2026-0001` (calendar year). Tally me har voucher type ka apna number, **financial year (Apr-Mar)** ke hisaab se 1, 2, 3... (verify: exact default behaviour). Hamare paas **Financial Year / Company** ka concept hi nahi.
4. **Bill-wise (New Ref / Agst Ref / On Account / Advance)** voucher line par hota hai. Hamare paas receipt / payment ki alag allocation tables hain, voucher line par bill reference nahi.
5. **Missing voucher fields:** reference no. / date, effective date, post-dated, optional voucher, cost centre, bill allocation, voucher-level GST details.
6. **Do jagah balance:** `Ledger.current_balance` ko **44 jagah, 20 files** me badla / padha jata hai (billing, receipts, returns, purchase posting, vendor payments, aging, statement...) aur saath me voucher entries se bhi balance banta hai. Tally me ek hi source (vouchers). Replica me ye drift ka risk hai — current_balance ko hatana padega ya sirf cache banana.
7. **Float amounts** (`db.Float`): voucher post me paise integer me tolte hain, par DB me float. Replica me Numeric / paise me store karna safer.
8. **COGS / Stock perpetual:** hamari books me har invoice par `Dr COGS, Cr Stock-in-hand` (batch cost se) auto aata hai. **Tally (standard) me aisa nahi hota** — Sales voucher me sirf party / sales / GST. Tally ka P&L closing stock se banta hai (Opening stock + Purchases - Closing stock). Accountant ko "Cost of Goods Sold" aur "Stock-in-hand" ki auto lines **ajeeb lagengi**. Decision: stock valuation Tally jaisa (inventory se closing stock) ya perpetual rakhein.
9. **Stock master:** Tally ke Stock Items / Units / Godowns / Stock Groups hamare Product, RM, Unit, Warehouse, FG batch se alag tarah ke hain (batch + production + QC hamare paas Tally se zyada hai). Mapping chahiye, replace nahi.
10. **Customer / Vendor = Ledger.** Hamare yahan party master banate hi ledger bante hain (Sundry Debtors / Creditors). Tally me ledger Accounts ke Masters me banta hai. Do jagah master ka matlab: Sales ki Customer master aur Accounts ka Ledger milke ek hone chahiye.

### B. Reports
| Tally | Hamare yahan |
|---|---|
| P&L aur Balance Sheet **horizontal, do taraf** (Dr/Cr side by side) | Ek column, upar se neeche |
| Group -> sub-group -> ledger -> **voucher tak drill-down**, Enter se | Sirf ledger statement tak link |
| Day Book (sab voucher, F-key se type filter, edit) | Day book hai, 500 limit, edit nahi |
| Outstandings (Bills Receivable / Payable, ageing) | Receivables (Sales me) aur Payables (Accounts me) alag pages, Tally format nahi |
| Stock Summary, Ratio Analysis, Cash Flow, GST reports (GSTR-1, 3B), TDS | Nahi |
| Period / date range ko F2 se badalna, F12 Configure | Sirf From / To date form |

### C. UI / UX
- Hamara UI = **Tailwind sidebar + white cards + mouse form**. Tally = **Gateway menu + keyboard-first** (F4-F9 voucher, Enter se field, type karke ledger chunna, Esc se wapas, Alt+... shortcuts). Verify: exact TallyPrime screen layout aur color accountant ke saath screenshot se.
- Abhi sirf sidebar search ka keyboard handler (`_sidebar.html`) hai. Tally jaisa flow ke liye **kaafi JS** chahiye. **CLAUDE.md §2: "sirf vanilla JS minimal"** — ye stack rule se takrata hai, isliye **user ki izaazat chahiye**: vanilla JS hi rahe par kaafi bada (keyboard engine), ya koi chhota library. Koi React/Vue nahi, ye pehle se tay hai.
- Page-by-page Tally screens ke mockup **abhi bane nahi** (`mockups/` me sirf purane module).

### D. Permissions / app structure
- Naye pages ko `app/auth/registry.py` + `guard_map.py` me map karna padega (startup self-check har endpoint maangta hai). Sales / Accounts ka menu badalne par role keys bhi badlengi.
- Koi committed test suite nahi mila (`tests/` nahi). A1-A7 ke tests chat me scratch scripts the. Replica ke liye **balance / tally / regression check** pehle likhne padenge, warna Tally jaisa banate waqt purana tootega.

## 3. Sales module ka Tally me kya (page-by-page)

| Hamara page | Tally me kya | Replica me asar |
|---|---|---|
| Quotation (Draft / Waiting / Approved / Ordered) | Tally me quotation nahi; **Sales Order** hai | Quotation hamari business zaroorat hai (cost, margin, below-cost lock). Tally ke bahar rakhna padega; Ordered hone par Sales Order jaisa |
| Dispatch / Challan (Ready -> Dispatched) | **Delivery Note** (inventory voucher, accounting nahi) | Challan ka format / flow Delivery Note jaisa; invoice link Tally ke "Tracking No." jaisa |
| Invoice | **Sales voucher** (F8) | Accounts ke andar Sales voucher; item-wise screen |
| Receipts | **Receipt voucher** (F6) | Accounts me, Tally entry screen |
| Sales return | **Credit Note** | Accounts me |
| Receivables / Statement | Outstandings / Ledger | Accounts reports me Tally format |
| Profit page | Tally me nahi | Business ka custom, Sales me rahe |

Purchase side bhi isi tarah: Purchase invoice = Purchase voucher (F9), Purchase return = Debit Note, Vendor payment = Payment voucher (F5), GRN = Receipt Note.

**Matlab:** user ka shaq sahi hai — Invoice, Receipt, Credit note, Purchase bill, Vendor payment Tally me **Accounts ke vouchers** hain, Sales / Procurement ke pages nahi.

## 4. Flow par asar (jo badlega)

1. **Invoice banane ki jagah** Sales se Accounts (Sales voucher). Dispatch ke baad invoice flow (jo abhi bana: Ready challan -> Invoices page -> Dispatch) Tally ke Delivery Note + Sales voucher + tracking jaisa dobara sochna padega.
2. **Invoice-before-dispatch rule** (user ka 9 Dec ka faisla) Tally ka standard flow nahi; Tally me Delivery Note pehle, invoice baad me ya dono kisi bhi sequence me. Ye rule rahe ya Tally jaisa, discuss.
3. **Cost-loss lock aur Owner approval** (quotation aur invoice par) Tally me nahi — business ka rule hai, rakhna hai.
4. **Customer / Vendor master** ka Ledger se milna.
5. **COGS / stock auto-posting** (upar A.8).
6. **Dashboard / attention entries / permissions / print formats** jo in pages par tike hain.

## 5. Prastavit steps (discuss ke baad tay hoga — har step Tally se verify karke)

- **T0** Verify: accountant ke saath asli Tally ke screens (Gateway, Voucher entry F4-F9, Day Book, P&L, Balance Sheet, Outstandings) ki list + screenshots. Mockup approve.
- **T1** Engine: financial year + voucher numbering, voucher alter (edit log), bill reference on lines, `current_balance` hatana, Numeric amounts. Purane data ka backfill (migration).
- **T2** Tally UI shell: Gateway-style menu, keyboard engine (F-keys, Enter / Esc, type-ahead ledger).
- **T3** Masters: Groups (default 28 jaise), Ledgers (Customer / Vendor ledger ke saath), Voucher types.
- **T4** Voucher entry: Payment / Receipt / Contra / Journal pehle (client ki sabse badi maang), phir Sales / Purchase / Credit / Debit note item-wise.
- **T5** Reports: Day Book, Trial Balance, P&L aur Balance Sheet (horizontal + drill-down), Outstandings / Ageing, Cash / Bank Book.
- **T6** Sales / Purchase pages ko in vouchers se jodna (Quotation -> Sales Order -> Delivery Note -> Sales voucher), purane pages ka kya karna.
- **T7** GST reports, TDS (baad me), data import / export (client ko Tally XML chahiye ya nahi).

## 6. User se tay karne ke sawal (meri recommendation ke saath)

1. **Tally ki scope:** Accounting + Sales + Purchase vouchers sab? -> Haan, par pehle Accounts (T1-T5), phir Sales / Purchase vouchers (T6).
2. **Voucher Alter** allow (edit log ke saath) ya sirf reverse? -> Tally jaisa **Alter + edit log** (audit trail rakhte hue; hard delete nahi, Cancel rahe).
3. **COGS / Stock:** Tally jaisa (closing stock inventory se) ya perpetual? -> Tally jaisa dikhana, andar inventory valuation hi stock deta rahe. Accountant ke saath tay.
4. **Keyboard JS:** vanilla JS hi par bada keyboard engine banane ki izaazat? (CLAUDE.md §2 ka apwaad) -> Haan, ek hi shared file me.
5. **Invoice-before-dispatch** rule rahe? -> Tally me aisa nahi; business rule hai, user decide.
6. **Quotation, cost-loss lock, Profit page** Tally ke bahar bani rahein? -> Haan (ye business ki zaroorat hai, Tally me hain hi nahi).
7. **Import / export:** Tally XML? -> client se pooch kar.
8. **Pehle kaunsa step:** T0 (Tally ke asli screens ki list + approve) — bina iske code nahi.

## 7. Risk

- "Exact replica" ka kaam bahut bada hai (Tally ke saalon ke features). Isliye step-wise aur har step Tally se verify.
- Purane live data (invoices, receipts, bills, ledgers) ka migration sabse risky hissa.
- Do saal ke Sales / Purchase screens (~12,000 line) ka kuch hissa naye flow me badlega.

---

## 8. USER KA FAISLA (9 Dec) - section 6 ke sawalon ke jawab

1. Scope: **pehle Accounts (T1-T5), phir Sales / Purchase (T6)**.
2. Voucher: **Alter + edit log** (Cancel rahega, hard delete nahi).
3. Stock / COGS: **Tally jaisa dikhana** (voucher me sirf party / Sales / GST; P&L me Opening + Purchases - Closing stock, closing stock inventory se).
4. Keyboard JS: **haan, ek shared vanilla JS file** (CLAUDE.md sec 2 ka apwaad, user ne maana).
5. Invoice-before-dispatch rule: **hatao, Tally jaisa flow** (user: "tally me jaisa flow hota uske jaisa karenge"). Matlab Delivery Note aur Sales voucher ka fixed sequence nahi; 9 Dec ka "Ready challan -> invoice -> Dispatch" gate T6 me Tally flow se badlega (tab tak abhi jaisa chalta rahega).
6. Quotation, cost-loss lock, Profit page: **Tally ke bahar bane rahenge**; approved quotation = Tally ka Sales Order.
7. Import / export (Tally XML): **abhi nahi**, client se pooch ke baad.
8. Pehle **T0** (asli Tally screens ki list + screenshots -> mockup approve), phir code. Checklist: `tally_t0_screens_checklist.md`.

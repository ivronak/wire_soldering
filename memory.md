# Project Memory — Decisions & Reasoning Log

Yeh file **kyun** wala context store karti hai — jab bhi koi bada decision liya jaaye (tech stack, workflow, naming, structure), yahan likhna hai taaki 6 mahine baad bhi yaad rahe "yeh aisa kyun kiya tha."

`tracker.md` batati hai **kya** hua aur **kab**. `memory.md` batati hai **kyun** hua.

---

### DECISION (2026-12-23): Live ko "asli jaisa" data se bhara (Aug-Dec 2026), DEMO label nahi; client Tally ko asli user ki tarah test kare
**Kyun:** live par abhi asli kaam shuru nahi hua, aur client ke accountant ko Tally view poore flow ke saath chala kar dekhna hai (masters, purchase / sales, receipt / payment, GST, reports). "DEMO" ya "Test" likha data confuse karta ("ye asli hai ya nahi"). **Kaise:** do scripts (`scripts/seed_accounts_entries.py`, `scripts/seed_chain_entries.py`), sab app ke routes se, isliye books balance hi rehti hain. Live par chalane se pehle service band + sqlite backup, test copy par pehle rehearsal (live jaisi settings: HTTPS cookie, ERP_DEV band). **Yaad rakho:** ye data client ko bataya jayega "test hai, asli entries apne purane Tally me hi rakho"; asli kaam shuru hone par (go-live) ye data hatana ya naya DB lena padega (`scripts/live_data_reset.py` jaisa tareeka, user ki permission ke saath). Purani seed scripts (`seed_demo_*`) alag hain aur "Demo" naam wale dummy data ke liye thi.

### DECISION (2026-12-08): Live Voice Browser Walkthrough Skill (`speak.py` + 2-phase pause rule), pre-scripted tour nahi
**Kya:** Demo / feature walkthrough ke liye koi baked-in `/demo/changes` route ya fixed JS script nahi rakhenge. Iske bajaye `live-voice-walkthrough` skill banaya gaya hai (`.agents/skills/live-voice-walkthrough/` aur `.claude/skills/live-voice-walkthrough/`) jo `scripts/speak.py` (`edge-tts` `hi-IN-MadhurNeural` + Windows `winmm.dll` MCI sync playback) ko live browser steps ke saath step-by-step chalata hai. Har form/modal step 2 phases me chalta hai (pehle kholo aur fields bharo → ruk ke awaaz me har field samjhao → phir submit karo aur destination screen dikhao). **Kyun:** User ne 8 Dec ko test karke bataya ki pre-scripted tours me audio aur UI sync bigadta hai, aur ek hi baar me form bhar ke submit karne se viewer samajh nahi paata kya bhara aur data kahan gaya.

### DECISION (2026-12-08): Point 3 — Review Stock alag module + `Unit.allow_decimal` master + Scrap Reuse (`MELT_REUSE`)
**Kya:**
1. Rejected / Hold stock ko `FGMovement` me daalne ke bajaye dedicated `ReviewStockItem` + `ReviewStockAction` tables aur `/review_stock` screen banayi (`APPROVED` hi seedha `FGMovement` me jaata hai; `REJECT` `/scrap` me; `REVIEW` tab tak Hold me rehta hai jab tak QC `Approve OK`, `Divert spool`, ya `Re-cycle` na kare). **Kyun:** `FGMovement` se costing/P&L/inventory valuation chalti hai; unverified QC hold maal ko FG valuation me mix karne se accounting aur dispatch stock galat ho jaata.
2. Whole-number validation ke liye code me `"KG"`/`"PCS"` hardcode nahi kiya — `Unit.allow_decimal` boolean master setting (`Masters → Units`, migration `a3c9e5d1f7b2`) banayi (`KG/GM/LTR/MTR = True`, `PCS/BOX/ROLL/SET = False`). Jab whole-only unit (`allow_decimal=False`) me Divert hota hai, toh fractional pieces (`5.76`) block hote hain aur whole-piece divert ke baad bacha extra KG trim apne aap Scrap Yard (`REVIEW_DIVERT_SCRAP`, `-DS` batch) me chala jaata hai. **Kyun:** `CLAUDE.md` rule "never hardcode units"; future me client naya unit add kare to code edit ki zaroorat na pade.
3. Scrap Yard (`/scrap?tab=yard`) me unpacked in-stock scrap batches ke liye **"Send to Melting"** (`POST /scrap/melt/<id>`) banaya jo `qty_kg` ko active `Released` / `In production` order ke Melting (`stage_type='melting'`) me `MELT_REUSE` ledger link se wapas `qty_in` (`remelt_kg_for`) me jorta hai. **Kyun:** Re-cycle kiya gaya metal actually wapas bhatti me pighalne jaata hai; sirf Scrap Yard me pade rehne se floor reality aur Melting yield balance match nahi hote the.

### DECISION (2026-12-08): Point 2 — Separate `hot_metal_alerts()` aur categorical machine palette (`cat1`–`cat7`)
**Kya:** `/dashboard` aur `/dashboard?tab=board` par `hot_metal_alerts()` ko `max_wait_minutes` threshold se alag rakha — `Waiting Hot Metal` / hold alert dikhata hai jab previous stage finish ho jaaye aur next hot-metal stage shuru na hui ho. Saath hi machine cards ke liye `cat1`–`cat7` categorical colors + inline SVG stage icons rakhe. **Kyun:** `max_wait_minutes` se dependent alerts miss ho sakte the jab stage SLA configure na ho, aur categorical palette ko status colors (red/amber/green) se alag rakhne se operator turant stage category aur bottleneck alert me farq dekh paata hai.

### DECISION (2026-12-08, baad me): Point 6 B ABHI NAHI banega — user ne skip kiya, Point 6 tick. Client ko chahiye hua to aage puchenge. Neeche ka design tab kaam aayega.
### (design note) Point 6 B — Output cost Red/Green ki limit FIXED Rs 23,000 NAHI, order ki apni ESTIMATED cost hogi
**Kya:** Production Output par order ki Actual material cost (jo RM issue hua uski value) us order ki Estimated cost se zyada ho to Red, kam / barabar ho to Green. Koi fixed Rs 23,000 limit nahi. **Kyun:** user ne bataya (8 Dec) — har order ka size alag hota hai, isliye har order ki limit uski apni estimated cost. **Baaki sawal:** estimated cost abhi kahin store nahi hoti (ProductionOrderLine me sirf `required_qty`, rate nahi); kaise nikalein — dekho tracker Current Focus.

### Dev setup (2026-12-04): local app 5001 par + Herd domain proxy, kyunki 5000 Windows ne reserve kiya hua hai
**Kya:** Is laptop par Windows/Hyper-V ne port **5000 reserve** kar diya hai (`netsh interface ipv4 show excludedportrange`), isliye Flask default port par bind hi nahi ho pata tha ("access permissions" error). Fix: `run.py` ab `ERP_PORT` env padhta hai (default 5000 hi rehta hai, normal chalane me kuch nahi badalta). Local run = `$env:ERP_PORT=5001` + `.\venv\Scripts\python.exe run.py`, aur Herd ne `wire-soldering-flask.test` ko `http://127.0.0.1:5001` par **proxy** kiya hai (`herd proxy wire-soldering-flask http://127.0.0.1:5001`) — isse preview par wahi URL chalta hai. **Kyun:** user ko preview me app dikhani thi, aur 5000 khali karne ke liye Windows/Hyper-V chhedna theek nahi.
**Dhyan:** proxy ka nginx conf Herd banata hai; `herd proxy ...` dobara chalane par conf reset ho jaayega. Us conf me ek chhota `location ^~ /herd-studio` block manually joda gaya hai (PHP `server.php` par) — warna Herd Studio ka loader 404 hota hai aur preview khulta hi nahi. Server band karne ke baad wahi steps dobara karne honge.

### DECISION (2026-11-24): "kaun ne kiya" ke liye naya People master NAHI — sab log Users me, Role se pehchaan
**User ne kaha:** "Naya People master nahi banate, user me hi wo banayenge... floor worker ko login pass de ya na de wo unka problem, par sab user wahin Users me banayenge role dekar."
**Kya:** ERP ke "operator / inspector / issued_by / received_by / written_off_by..." (abhi free text) aage **Users table** se dropdown banenge (active, Developer nahi). Document par created/approved/cancelled-by = login user se automatic. Floor worker bhi Users me, uska Role (jaise Operator / Lab / Store) pehchaan. **Kyun:** do list (Users + People) ka jhanjhat nahi; ek hi jagah. **Bache sawal** (mobile optional, "Login allowed" switch, picker filter, role filter) aur poora flow: `user_in_erp_flow_2026_11_24.md` section 12. Abhi kuch build nahi.
**Update (baad me, user):** "Abhi jaisa hai waisa hi rehne de, Admin ko login dena hoga to password dega warna nahi" → **koi "Login allowed" switch nahi, Users screen / login me koi badlav nahi, mobile zaroori jaisa hai.** Picker = saare active users + role label + search; Role filter abhi nahi.

### Phase 0 build started — P0-1 done (2026-11-23)
**Kya:** User ke 'haan' par P0-1 bana: `app/auth/registry.py` (47 pages + 4 admin pages + special `stock_adjustments.approve`, ek hi list), models `User/Role/RolePermission/AdminCeiling/AuditLog`, migration `d4e1b7a9c2f5` (5 tables + 6 starter roles; migration self-contained, registry import nahi karti). **Kyun:** flow doc section 11 ke faisle. **Test:** DB copy par up/down/up + 36 checks pass; local DB migrated (backup `instance/erp.db.before-p0-1-20261123`). Abhi uncommitted; live par kuch nahi. Next P0-2. Details: `phase0_auth_roles_flow_2026_11_23.md` + tracker Current Focus.

### Phase 0 DECISION (2026-11-23, late): user "type" hata diya — sirf Role (Developer + Admin bhi roles)
**User ne kaha:** "type wala hata de... Developer aur Admin ke siva baki sare roles aur user abhi ke liye hata de... hum type par nahi role par kaam karenge, Developer aur Admin bhi role hi hain."
**Kya hua:** naya migration `f7b1d4e8a2c6` (roles.system_key = 'developer' / 'admin' / NULL; Developer + Admin roles insert; purane users map; baaki users + 6 starter roles delete; `users.kind` drop, `users.role_id` NOT NULL). `User.kind` ab sirf read-only property (role.system_key se) — column nahi. Users form me ek hi Role dropdown (type radio nahi). Developer role UI se kisi ko nahi milta (sirf `flask create-developer`); Admin role sirf Developer deta hai; dono built-in roles ka naam / rights / status UI se nahi badalte (Admin ke rights = "Admin access" screen); Developer role Admin ko dikhta hi nahi (roles + users list, 404). Baaki roles Admin khud banata hai (koi starter role nahi). Naam 'Admin' / 'Developer' custom role ko nahi mil sakta.
**Kyun:** ek hi concept (role) — type + role ka double system confusing tha. **Test:** t_mig 10/10 (data ke saath upgrade/downgrade), t_roleonly 62/62, t_auth 134/134, t_admin 110/110.

### Sidebar redesign (2026-11-24, uncommitted)
**User ne kaha:** "side bar ka ui ux improved karna he aur module wise group tabs banao jise drawer se open close kar paye".
**Kya hua:** sidebar ab registry se bana data-driven drawer menu: `app/auth/nav.py` (module -> sub-group -> pages, sirf user ke dekhne layak, icons) + `app/templates/_sidebar.html` (markup, CSS, JS) ; base.html me sirf `{% include %}`. Naya page registry me jodo = sidebar me apne aap. Dashboard akela link. Drawer ka state localStorage me; active page ka drawer hamesha khula. `.nav-link` class aur `aside` tour.js ke liye same (tour.js navLink ab drawers kholta hai via `window.ErpNav.reveal`). **Kyun:** 50+ links ek lambi list me the. **Test:** t_nav 23/23 (51 pages active+drawer, limited role, Admin).
**Branding (24 Nov):** user ne Nrupex logo sidebar + login pe lagwaya; browser tab title "X · Nrupex ERP" (pehle "Wire Soldering ERP", 14 templates) aur favicon `app/static/img/favicon.png` (client logo ka blue X mark, transparent 128px) base.html + auth/plain.html me. Demo tour page (Gujarati) aur print templates alag, unchanged.

### Phase 0 security review fixes (2026-11-23 raat, uncommitted, live untouched)
**Kya:** P0-8 review (multi-agent workflow) ke ~25 confirmed findings fix kiye. Faisle jo yaad rakhne hain: (1) **Lockout sabke liye same 15 min** - Developer ka chhota lock hataya, kyunki alag time/message se pata chalta tha ki number Developer ka hai. (2) **Logout = session_version +1** (us user ke saare cookies band), password change bhi. (3) **Role rank rule:** non-Developer sirf wahi role/user chhu sakta hai jo uski apni (ceiling se clamped) rights ke andar ho - inactive/high roles par bhi lagu; 'Above your access' label. (4) **Role name look-alike block** (Admin/Developer ke hidden char, mixed-script, ALL-CAPS). (5) Mobile sirf ASCII digits (6-9 se shuru, 10 digit). (6) Password: 10+ (max 128), blank nahi, kam se kam 5 alag characters. (7) Change-password par bhi throttle; login_failed audit sirf pehli + lock par (spam nahi). (8) CLI commands ERP_SECRET_KEY ke bina nahi chalte. (9) Users/Roles ke Add/Edit form GET bhi Edit level maangte hain (View-only ko khaali form nahi dikhta). (10) Reset-password confirm me naam JS string me nahi, data-name attribute me (XSS). **Doosra re-review (4 agents + skeptics) ke fixes:** (11) login me koshish verify se PEHLE atomic gin li jaati hai (parallel requests 5 se zyada guess nahi kar sakti), (12) IP-wide lock: ek IP se 40 galat koshish (kisi bhi number par) = 15 min lock, audit/table spam bounded, (13) Admin/CLI unlock change-password lock bhi saaf karta hai, (14) role/user naam me invisible/combining/bidi akshar refuse + role ka look-alike skeleton check.
**Kyun:** adversarial review me ye sab real attack/bug nikle; ek-ek ka regression test t_secfix (67 checks) me hai. **Open:** cost figures (quotation below-cost, invoice approval cost/loss, production output batch cost, variance cost impact) View-only users ko dikhte hain - alag permission banani hai ya nahi, user ka faisla baaki.

### Phase 0 build P0-2 ... P0-7 done (2026-11-23, uncommitted, live untouched)
**Kya bana:** login sirf mobile + password (lockout DB me, 5 galat = 15 min; Developer 30 sec), ek deny-by-default guard (`app/auth/guard.py` + `guard_map.py`), CSRF (`csrf.js` + Flask-WTF), session_version, security headers + no-store, CLI (`create-developer`, `reset-password`, `unlock-user`), sidebar / Edit buttons / cross-page links permission se chhupte hain (`can`, `can_edit`, `can_do` template helpers; `can_do` guard ke SAME rule se), 4 admin screens (Users, Roles matrix 3-level, Admin access = Developer ka ceiling, Audit log Developer-only). Local DB migrated to `e5f2c8b0d3a6` (backup `instance/erp.db.before-p0-2-20261123`).
**Audit se bade faisle (guard_map):** (1) Move / Release / Start / Reschedule ab sirf **Production planning Edit** se (pehle production_orders bhi chalta tha — order-entry clerk queue nahi chala sake). (2) `production_orders_expected` preview ab **Edit** (andar tentative DB write + rollback hota hai, SQLite lock). (3) 4 fetch routes JSON_ENDPOINTS me. (4) Stock valuation figures (Stock ledger / lot / finished goods) aur Production order Completed-tab cost ab `valuation` / `costing` key ke peeche. (5) Demo tour launcher sirf Developer ko; `tour_shortage_order` ab `test_client` nahi, seedha view function bulata hai. (6) Purchase return save ke baad jisko Purchase return page nahi milta use invoices page par bhejte hain.
**Abhi nahi (user ka faisla chahiye):** quotation 'below cost', invoice 'cost / loss', production output batch cost, variance cost impact abhi bhi un pages ke View users ko dikhte hain (field-level cost secrecy flow doc me 'baad me').
**Kyun/How:** AI likhta hai + user review (manual-learning mode user ne Phase 0 ke liye hataya). **Test infra:** `scratchpad/costdemo/p0/` (t_auth 134, t_admin 110, t_ui view 141 / edit 94 / Developer parity 201 pages, loginshim.py = purani regression scripts login ke saath).

### Decision: Auth / user / role (Phase 0) Sales ke BAAD; BOM / Recipe alag module nahi (2026-10-19)
**Kya:** user ne kaha "abhi hum auth aur user / role module nahi bana rahe, pehle sales tak saare module bana dete hain, phir jayenge." Isliye Phase 0 (login, RBAC, audit trail) jaanbujhkar Sales (Phase 6) ke baad. Tab tak portal par login nahi hai (jiske paas link hai wo sab dekh sakta hai); PO print par sirf blank "Prepared by / Approved by" lines. **BOM / Recipe:** sidebar se link hata diya — recipe Product Master me hi hai aur Production Order use copy karta hai (2026-10-02 ka decision "Alag BOM nahi" hi chal raha hai). **Kyun:** pehle poora business flow (kharid → stock → production → bikri) chale, phir permissions us flow par lagayein — warna har naye module par do baar kaam. **Dhyan (jab Phase 0 aaye):** `created_by` / `approved_by` har document me, approvals (Adjustment approve, PO confirm), audit trail, E-Way / print par naam. Abhi sirf `created_at` hai. **Roadmap Sales tak** aur phase-wise sachi sthiti: `tracker.md` Current Focus aur `development.md` §13.

---

### Decision: `created_at` (F1) — UTC store, IST dikhao, purani rows khaali (2026-10-16)
**Kya:** `CreatedAtMixin` (models.py) har model me `created_at = DateTime, default=utc_now, nullable=True`. Dikhane ke liye `app/timeutil.py` ka `format_ist` (Jinja filter `|ist`). **Kyun UTC:** server (VPS) ka clock UTC hai, local PC ka IST — DB me ek hi standard rakhna warna do jagah ke times mix ho jaate. India me DST nahi, isliye +5:30 fixed offset (zoneinfo/tzdata Windows par extra dependency hoti). **Kyun nullable:** purani rows ka asli time kisi ko nahi pata; jhoothi value (migration ke time ka timestamp) bharne se galat audit trail banta. UI me purani rows par "Entered" line hi nahi dikhti. **Seekh:** `Column` mixin se har subclass ko apni copy milti hai (FK ke bina); `flask db migrate` ne SQLite par bhi seedha `add_column` banaya (table recreate nahi). Bulk edit ke liye regex se `(db.Model)` → `(CreatedAtMixin, db.Model)`. Test-lesson: Pending tabs me alag type ki rows hoti hain (PO / lot), isliye har tab par sahi row-type ka check likho.

---

### Decision: Client feedback round 3 — 9 changes, purane decisions jo badlenge (2026-10-14, abhi sirf note)
**Date:** 2026-10-14. User ne client ke 9 changes bataye (poori list + meri samajh + sawal: `tracker.md` F1–F9). Code abhi nahi badla.
**Jo purane decisions SUPERSEDED hain (client ne naya bola):**
1. **Purchase Invoice qty:** pehle "sirf QC-passed qty ka bill (billable = passed − billed)" (2026-10-08). Ab: **vendor ka invoice final, GRN me jitni qty aayi uska poora** (rejected samet); invoice par bas note ki itni qty rejected hai, jo Purchase Return se handle hogi. Kyun: vendor to jo bheja uska hi bill banata hai; hamari taraf se kaata hua bill vendor ke bill se mel nahi khata.
2. **Invoice kis par bane:** pehle lot / line select karke. Ab: **poore PO ya poore GRN ke against, ek-ek line nahi** (meri recommendation: ek GRN = ek invoice).
3. **Purchase Return limit:** pehle sirf "billed − returned" per invoice line. Ab: return line par source **Passed / Rejected**, aur dono ki limit alag.
4. **Return charges ke shabd:** pehle "vendor deducts / vendor pays back" (2026-10-09, non-technical ke liye). Ab sirf **Add / Minus**.
5. **Charges par GST:** ab charge-wise GST nahi; charges + items ke total par ek jagah GST (PO me bhi). Per-unit cost dikhe.
6. **Inventory S0 Q2 (rejected maal kahan):** client ne indirectly bata diya — rejected maal QC Hold me "Rejected" rahe aur Purchase Return (Rejected me se) ya scrap se nikle. Phase L2 ka kaam ab zaroori; Q1 (stock kab) aur Q5 (QC equality) abhi bhi khule.
**Nayi cheezein (decision nahi, requirement):** har record par date + time (IST; server UTC hai); docket me partial GRN ki saari lines; Inward QC aur journey-end list PO-wise grouped; rejected qty ka full management.
**User ke jawab (2026-10-14):** F1 = auto `created_at` har table par (IST); F2 = docket me har GRN ki receipt alag (250 + 250, total nahi) date-time ke saath; F3 = PO-wise grouping **saare stages me** (GRN, QC, Invoice, Return, docket); **naya F10** = PO Confirm ke time (vendor invoice dalte waqt) PO edit (rate change); **naya F11** = Inward QC me file upload; F9 = return charges PO ke charges se, GST PO jaisa.
**Code ki sachchai (F9):** abhi GST sirf line-wise hai aur charges untaxed hain (PO, Invoice, Return teeno me). Client ka rule: charges bhi taxable value me, GST neeche ek jagah. Recommendation: charge ko lines me value-anupaat me baanto aur har line ke rate se tax lo (mixed-rate lines ke liye standard tareeka); CA se confirm.
**F5/F6 recommendation (user ke OK baaki):** ek GRN = ek Purchase Invoice (saari lines, received qty poori, rejected note), QC final ke baad; PO-confirm wala invoice = proforma / rate lock (no ledger); rate PO se, vendor ka bill alag ho to edit + flag; ek bill do GRN = abhi nahi; purane 2 test invoices cancel + dobara.
**TAY (2026-10-16):** F9 = charge ka GST lines me value-anupaat se baant ke har line ke rate se; F10 = PO Confirm par rate / qty / tax / charges sab editable; F5/F6 recommendation (ek GRN = ek invoice, poori received qty, QC final ke baad) user ne approve ki. Ye upar ke "jawab" aur "recommendation" paragraphs ko final banata hai.
**How to apply:** in 9 me se koi bhi code karne se pehle F-points ke "Sawal" tracker.md me padho aur user se confirm karo; Purchase Invoice / Return / docket ke purane tests (`scratchpad/prtest/*`) rule badalne par update karne honge (billable = received, return source, charges).

---

### Decision: Inventory (stock ledger) — plan (2026-10-13, S0 ke jawab baaki)
**Date:** 2026-10-13. User ne agla module Inventory chuna. Plan Claude workflow se bana (spec + 4 mockups + code hooks + costing padhe; 2 alag design; skeptical reviewer). **Stock ledger = bank passbook:** ek baar likhi line badalti / delete nahi hoti; balance = lines ka `SUM`; galti = ulti (reversal) row.
**Spec ki asli dikkatein jo mili:** (1) spec 5.1 (GRN → QC hold, QC accepted → RM) aur 5.2 ("Purchase Invoice submit → stock increase") ek doosre ko kaat-te hain; (2) stock_valuation mock me ek company-wide FIFO / WAVG toggle hai jabki spec aur `RawMaterial.valuation_method` per-material hai; (3) negative stock par repo kuch nahi kehta; (4) spec 22 ka `stock_ledger` bahut chhota hai (date, type, ref nahi); (5) mocks me "New" buttons hain jo auto-flow rule se takrate hain; (6) mock me adjustment reasons hard-coded hain; (7) `unit_conversions` table nahi bani, PO line ki unit aur raw material ki base unit alag ho sakti hain; (8) QC reject mock me kahin gayab ho jaata hai, kahin scrap me; (9) valuation method server par validate nahi hota; (10) final QC immutable hai aur GRN cancel / edit route nahi hai.
**Design decisions (reviewer ke):** do tables `stock_lots` (lot = ek GRN line, `lot_code` LOT-0001, `grn_line_id` UNIQUE, `vendor_batch_no` sirf snapshot) + `stock_movements` (`movement_date`, `posted_at`, `raw_material_id`, `warehouse_id`, `lot_id`, `movement_type`, signed `qty` 4 dp, signed `value` 2 dp, `ref_type` / `ref_id` / `ref_no` / `line_key`, `reverses_movement_id` self-FK, `note`; partial unique index `(ref_type, ref_id, line_key, movement_type)` jahan `reverses_movement_id IS NULL`, aur `reverses_movement_id` UNIQUE). Value shuru se (NULL baad me bharne se history UPDATE hoti). Balance / unit cost store nahi, read par derive. Movement types abhi: GRN_RECEIPT, QC_OUT, QC_IN, PURCHASE_RETURN (reversal wahi type, ulta sign); reserved: COST_REVISION, ISSUE_TO_WIP, TRANSFER_*, ADJUSTMENT_*, OPENING, MEMO_RETURN, MEMO_SCRAP, PRODUCTION_OUT. Value rule (`value_for_out`): lot ka poora bacha qty nikle to poori bachi value, warna `q2(bachi value x qty / bachi qty)` — 50 KG @ 45 = 2,250.00 → QC out 40 = 1,800.00, QC Hold me 10 KG = 450.00. Float columns, par saara arithmetic Decimal(str(x)) + ROUND_HALF_UP wale `money.py` helpers se (Numeric abhi nahi: SQLite REAL hi rakhta hai, Decimal+float TypeError). Append-only SQLAlchemy `before_update` / `before_delete` listener. Stock code `app/inventory/posting.py` me; `purchase_invoices/posting.py` sirf invoice / return events ke liye (wording update). Lot ledger ka running balance Python loop (id order), SQL window function nahi.
**Movement rules:** R1 GRN post (Draft par kuch nahi) → har line par lot + GRN_RECEIPT +qty QC Hold me (PO warehouse ki branch ka active QC_HOLD), value = qty x PO rate; guards: PO warehouse type RM, branch me QC_HOLD, `po_line.unit == raw_material.base_unit`. R2 final QC (Draft par kuch nahi): passed > 0 → QC_OUT -passed (QC Hold) + QC_IN +passed (PO warehouse), value `value_for_out` se; rejected qty move nahi hoti, memo se koi row nahi. R3 rejected QC Hold me "Rejected" label ke saath jab tak memo action (L2). R4 Purchase Invoice post / cancel par qty nahi. R5 Purchase Return post: lot ki QC_IN row wale warehouse se -qty, pehle on-hand check (`read_return_form` + posting dono, "Only X KG of this lot is still in stock"). R6 return cancel = counter-rows, koi guard nahi. R7 negative stock nahi (4 dp round karke compare). R8 value rule upar. R9 koi UPDATE / DELETE nahi, double click partial unique index se rukta hai. R10 `movement_date` = document ki business date. R12 purane GRNs ke liye backfill (S23) wahi posting functions se.
**Jaan-boojhkar nahi (rejected ideas):** qty-only ledger jisme value baad me bharte; rejected qty ko QC_REJECT row se gayab karna (shelf se kam dikhta); QC Hold → Scrap transfer ko normal exit banana (vendor ko wapas bhi jaata hai); stock Purchase Invoice par banana (bills partial aur baad me aate hain, passed-par-unbilled maal dikhta hi nahi); Numeric abhi; mutable balance / FIFO layer tables; `batch_lot_no` ko lot ID banana; company-wide FIFO toggle; SQL window function; `txn_id` / `cost_status` / stored `unit_cost` / CheckConstraint pehle slice me; TRANSIT warehouse type aur assumed Low / Excess alerts; stock code `purchase_invoices/posting.py` me.
**Pehle slice ke baad ke phases (L1–L7):** final QC / GRN reverse (counter-rows, sirf tab jab lot billed / returned / moved nahi), Rejection Memo exit, invoice cost true-up (`Charge.capitalise_to_stock`, `COST_REVISION`), FIFO / weighted average + Material Issue, Stock Transfer, Stock Adjustment (reasons ka master), Opening stock + alerts (Numeric shift ke saath).
**Sawal S0 (jawab chahiye):** Q1 stock QC pass hote hi use ho sake (bill se pehle)? (default haan) · Q2 rejected maal vendor ko wapas / scrap / re-test, kaun sambhale, tab tak kahan? (default QC Hold me "Rejected") · Q3 stock kabhi minus? (default kabhi nahi) · Q4 hamesha jis unit me kharidte hain usi me stock (spool / roll / box me kharid KG me use)? (default haan; PO unit != base unit par GRN refuse) · Q5 final QC me passed + rejected == received zaroori? aur PO-2026-001 line 1 ka purana 10 % discount estimated cost me ginein? (default: zaroori; discount ginein) · Q6 ek branch me kai QC Hold / RM warehouse? Ahmedabad Plant ka koi warehouse nahi. **Baad ke / CA:** Q7 kaun se charges material cost me (Shipping, Labour Charge?), purchase ke baad cost ka farak kahan; Q8 har RM par FIFO ya weighted average, FG / WIP / scrap par? perpetual ya periodic (spec 5 aur 11.5 alag kehte hain); Q9 reorder / min / max ka matlab, alert kaun paaye, expiry wale items; Q10 apne lot number / barcode; Q11 physical count kitni baar, adjustment approve kaun aur kis amount se; Q12 branches ke beech GSTIN alag? transit ka malik; Q13 go-live opening stock aur cut-over date, 3 test lots rakhein?; Q14 Transfer / Adjustment / Opening par "New" button (auto-flow ka apvaad)?
**Risks:** spec 5.1 vs 5.2 pehle tay ho (CLAUDE.md 6 guess mana karta hai); final QC aur GRN ko fix karne ka rasta nahi jab tak L1 — asli use se pehle L1; 5 code paths me hook (grns_add, grns_post, inward_qc_add, post_return, cancel_return) — ek chhoota to ledger chupchap galat, isliye `stock_check` (S22) aur backfill; learner load 27 steps (S6, S8, reversal sabse mushkil concepts); float compare 0.1 + 0.2 bug (round karke hi compare); value PO rate ka estimated hai, vendor ledger invoice ka — dono L3 tak alag, har value column par "estimated"; rejected stock QC Hold me tab tak jab tak L2; user-typed dates, repost engine nahi; SQLite foreign key enforce nahi karta (sab check code me); Alembic partial index ka `sqlite_where` gira sakta hai — migration padho; warehouse / RM master edit se history ki vyakhya badal sakti hai (S24–S25 locks real use se pehle); unit lock se asli kharid (spool / roll / box) ruk sakti hai — `unit_conversions` shayad chahiye; double count (backfill + opening stock); accounting handoff: vouchers `(ref_type, ref_id)` se rows padhenge.

---

### Lessons: Docket build + 2 round adversarial verify (2026-10-13)
**Date:** 2026-10-13
**Kya:** Docket user ke "A tum karo" par Claude ne banaya. Pehle user ko docket ka matlab saral shabdon me samjhaya (ek PO ke saare documents ek page par, sirf padhta hai) — user ne bataya tha ki use docket samajh nahi aa raha (Purchase Return tak sab yaad hai). **Naya module shuru karne se pehle pehle simple Hinglish me "ye kya hai, kyun" batao, step IDs / jargon se nahi** (CLAUDE.md rule dobara toota tha).
**Status ke shabd confuse karte hain:** ek hi shabd "Partial" PO, GRN aur QC me alag matlab rakhta tha; user ne screenshot bheja "patti ke 50 pcs aa gaye phir bhi Partial kyun?" (wo QC ka status tha; PO partial isliye tha ki Lead 100 me se 50 hi aaya). Docket me label **quantities se** nikalte hain ("40 of 50 passed", "Partly received: 1 of 2 items fully received. Still to come: Lead 50 KG."), stored status se nahi — stored status lag sakta hai ya galat ho sakta hai. DB ka status nahi badla, sirf dikhane ka naam.
**Asli bug (GRN module):** `refresh_po_status` sab lines ki qty jod deta tha (KG + PCS) aur ek line ka over-receipt doosri line ki kami chhupa deta tha → PO "Closed" aur uski GRN nahi ban paati. Har line alag dekho. Aisa bug tab dikha jab doosre ne docket tod ke dekha — naye feature ka test purane module ke chhupe bug bhi pakadta hai.
**Verification ka tareeka jo kaam aaya:** (1) 4 alag tester agent har ek DB ki copy par (asli DB kabhi nahi) — data audit (independent SQL se har number), robustness / security (XSS, dangling rows, fuzz 8,500 renders, query count), conventions + print (headless Chrome A4 PDF), completeness critic. (2) Fix ke baad **fresh** agents ka dusra round: purane findings ka regression + "non-technical padhne wala" reviewer. (3) Apna regression test (`docket_v3`) jo naye behaviour ke har fix ko pakde. Round 2 ke findings zyadatar "FIXED" nikle aur naye wording / layout ke sudhar aaye. **Seekh:** testers ke 50+ findings me se sab ko mat karo — jo galat data / crash / confusing wording / print toot-na hai wo karo; jo sirf corrupt DB rows se banta hai (UI se nahi) uske liye bas guard / note.
**Chhote technical seekh:** Python ka `%g` 1e+06 / 6 digit par kat deta hai — quantity ke liye apna `format_qty`; lab ke readings ke liye 8 decimal (99.49999 limit 99.5 jaisa na dikhe); rate 2–4 decimal; paisa Indian grouping (5,95,900.00) jaisa baaki pages dikhate hain. Print CSS: heading / block header `break-after: avoid`, har lot ka alag `<tbody>` (`break-inside: avoid`), bade blocks tootne dein, aakhri block + sign lines ek `.endkeep` me, `@page` margin boxes se har page par PO no. + "Page x of y", `opacity` se dim nahi (padhna mushkil) — dashed border + halka grey header. Mixed bill / return me "This PO's lines + Other lines (not shown here) + charges = whole bill total" dikhao taaki numbers jodne par mel khaye. Docket jaisi read-only pages ko `grep commit / add` se saabit karo.

---

### Decision: Procurement docket + TDS 194Q — plan (2026-10-09)
**Date:** 2026-10-09 (user: "1 or 2 karne he" = TDS 194Q aur docket, dono). Plan Claude ke workflow se bana (4 readers + 2 design / feature + reviewer, sab read-only).
**Order:** docket pehle, TDS do stage me; TDS ka **switch OFF** rahega jab tak CA ke jawab yahan likhe na jayein.
**Docket v1:** read-only, standalone, A4-printable page per **PO** (`/purchase_orders/<po_id>/docket`), PO print jaisa look, letterhead nahi. `build_docket(po)` (`app/purchase_orders/docket.py`) loops se: `po.grns` (deleted skip) → `grn.lines` → `gl.final_qc` (+ `qc.memo`, `qc.results`) → `gl.invoice_lines` → `il.invoice` (dedupe by id, Cancelled dimmed, deleted skip) → `invoice.returns`. `PurchaseInvoice` me `po_id` **nahi** (bill vendor ka hai, kai POs ke lots mila sakta hai) → mixed bill par sirf **is PO ki lines** + note "This bill also covers other POs"; return bhi sirf wahi jisme is PO ki line ho. Paisa sirf **stored totals** ("Bill total", "Return total"), dobara nahi nikalte. Koi table / column / migration / commit nahi; ledger ka text nahi (TDS aane par galat ho jaata). Entry: PO row ke Actions me chhota "Docket" link (Draft ko chhod ke), "New" button / sidebar nahi. Sirf PO ki vendor-invoice file link hoti hai; uploads / document-type tags tab tak nahi jab tak client na bole. Draft QC dikhta nahi (`final_qc` ki definition). Mock: `mockups/purchase_docket.html`.
**Docket ke sawal (client / user):** (1) sirf screen + print, ya files upload bhi (challan photo, QC report)? 10.8 ka asli meeting text repo me nahi — user ke paas ho to dena. (2) "ek purchase" = ek PO (default) ya ek bill? (3) Draft / Cancelled dikhane (default haan) — Rejection Memo aur Returns (default haan). (4) Amounts dikhane ya sirf numbers / dates / qty? (login nahi, link se sab dikhega). (5) Browser print / PDF kaafi hai? Prepared / Approved by sign lines chahiye? (6) mixed bill par sirf is PO ki lines (default) ya poora bill? (7) QC detail: sirf result + qty, ya poori test table?
**TDS 194Q v1 (saare legal defaults = "pending CA"):** settings ek-row table `ErpSettings` (`tds_194q_enabled` False, `tds_194q_rate_percent` 0.1, `tds_194q_threshold` 5000000; seed migration me; **TaxRate me nahi** — wo GST dropdown ke liye hai). `Vendor.tds_applicable` (default tick). Bill **Post** par TDS ek baar nikal ke bill par freeze (`tds_rate`, `tds_base`, `tds_amount`, `posted_at`; `net_payable` property) — settings baad me badle to purane bill nahi badalte. Formula **sirf excess par**: `part = max(0, before+base-limit) - max(0, before-limit)`, `TDS = part x rate / 100`, `Decimal(str(x))` + `ROUND_HALF_UP` paise tak (Python `round()` half-paisa tie galat karta hai). Base = `subtotal + charges_total` (**GST bahar**) ek hi helper `tds_base_of(invoice)` me. FY = `invoice_date` se 1 Apr–31 Mar (`FY_START_MONTH = 4` constant, Company master aane par wahan). Saara paisa `posting.py` me; stage 2 me vendor ledger **net of TDS** (`total - tds`) credit hoga aur cancel wahi net reverse karega; `tds.py` sirf calculate karta hai. Koi "TDS Payable" ledger / entry table abhi nahi (Phase 7 vouchers me Dr/Cr ke saath); "TDS to deposit" = Posted bills ka `tds_amount` jod (report). Cancel guard: kisi bhi Posted bill ko cancel nahi kar sakte agar usi vendor-FY ka baad me post hua bill `tds_amount > 0` rakhta ho. **Returns v1 me TDS / running total nahi badalte** (spec chup hai; FY ke returns CA ke review ke liye list me). Draft bill par "TDS if posted now" dikhta hai. Vendor PAN khaali + TDS > 0 par warning.
**CA ke sawal (jab tak jawab nahi, switch OFF):** (a) Rs 50 lakh paar karne par tax sirf excess par ya poori kharid par? rate 0.1 % aur section number FY 2026-27 ke liye (Income-tax Act 2025 me renumber ho sakta hai; 206C(1H) abhi laagu?) (b) GST (alag dikhne par) base se bahar? freight / charges andar (Minus ghatao)? (c) kab katna: bill post (credit) par, ya payment par, ya dono me jo pehle? FY invoice date se ya posting date se? (d) exact entries: TDS payable kaunsa ledger? vendor payable gross ya net of TDS? bill cancel / baad ki payment par kya? (e) kya purchase returns aur cancelled bills vendor ka FY total aur kata hua TDS ghatate hain? agle FY ka return? (f) buyer turnover shart (pichla FY > Rs 10 cr) poori hai, kahan likhein, aur kaun har April confirm kare? PAN nahi / lower-deduction certificate / 206C(1H) wale vendor? (g) rounding: paise tak, ya rupaye tak? 
**Client ke sawal (TDS):** go-live mid-FY ho to har vendor ki 1 April se kharid (opening purchases field banana padega); TDS deposit / challan / Form 26Q / 16A reports kab chahiye?
**Risks / seekh:** (1) legal defaults assumption hain — isliye switch OFF + ek helper per rule + rate / limit settings me. (2) rate / limit saal ke beech na badlo (April me hi). (3) Posting order aur back-dated bills tay karte hain kaunsa bill limit paar karta hai — frozen value dobara nahi nikalti (`posted_at` + cancel guard). (4) Vendor payable net of TDS hone par aage ka Payments module net hi settle kare; Phase 7 me ise Dr/Cr vouchers me dobara banana hoga (posting.py me hi). (5) Float me 0.1 % ke sum paise me khisak sakte hain → Numeric(12,2) shift me `tds_base` / `tds_amount` bhi. (6) SQLite migrations: NOT NULL column ke liye `server_default`; autogenerate seed row nahi banata (haath se `op.bulk_insert`); applied migration edit nahi; har upgrade se pehle `erp.db` backup. (7) Docket me har lot par `final_qc` / `billed_qty` ek query chalate hain — abhi ke size par theek. (8) `purchase_orders_invoice` file route me login / `is_deleted` check nahi — Phase 0 permission list me.

---

### Decision: Purchase Return — design, charges ka matlab, saral UX aur seekh (2026-10-09)
> ⚠ **2026-10-14: charges ke plain words ("vendor deducts / pays back") SUPERSEDED → sirf Add / Minus; return limit ab Passed / Rejected alag** — dekho "Client feedback round 3" upar.
**Date:** 2026-10-09
**Kya (rules):** Return sirf **Posted bill** ke against, bill ki **line** wise qty. `returnable = bill line qty − active returns ki qty` (Cancelled / is_deleted nahi ginte). **Bill Posted hi rehta hai** aur lot ki `billed_qty` **nahi ghatti** (maal wapas gaya, dobara bill nahi hoga) — return alag document (debit note) hai jo vendor ka payable ghatata hai; ledger `current_balance −= total` (Dr = minus), saari ledger logic `posting.py` (`post_return` / `cancel_return`). Return seedha **Posted** (Draft nahi), baad me Cancel (reverse). **Jis bill par active return ho wo cancel nahi hoga** (server guard `for` + `continue`; template me Cancel button chhupa diya). Return line par sirf `qty` — paisa **bill line ke rate / discount / tax se property** (`taxable_amount`, `tax_amount`): copy isliye nahi ki source line kabhi badalti nahi. Totals server nikalta hai (line-wise round 2), total negative nahi. Return number `PR-year-NNN` (return date ka saal, Cancelled bhi ginte hain — number dobara nahi aata). Return date bill date se pehle nahi. Reason zaroori (free text, master nahi).
**Charges (user ne bola "return me bhi charges lagte he"):** Charges Master se, bill / PO jaisa, charges par GST nahi. **Add / Minus return ke total ke hisaab se:** `total = goods + GST + charges`, payable utna ghatta hai — **Add** = vendor hamara kharcha lauta raha hai (return freight), **Minus** = vendor apni fees kaat raha hai (handling / restocking). DB me `add` / `minus`, par **screen par saade shabd**: "Vendor deducts this from our credit" / "Vendor pays this back to us". Original bill ke charges return me apne aap wapas nahi aate (vendor lautaye to "Add" charge se).
**UX principle (user: "non technical bhi aasani se samjhe warna ghadbad ho sakti he"):** jargon nahi (Dr/Cr, Add/Minus, ledger sign): 3 numbered sawaal (kya wapas? kab-kyun? extra charges?), "You can return" column (limit pehle dikhe, galat qty par "Too much"), summary sirf shabdon me ("Vendor will credit us ₹X", "Bill total after return"), tasalli ki line ("The original bill stays as it is"), Post par plain-English confirm. **Naya screen banane se pehle mockup (visualize) dikhao, tab banao** — user ne mockup dekh ke "thik he" kaha. Entry point: Purchase invoice → Completed → Posted bill ka **Return** button (auto-flow rule); Purchase return page = ek list (Pending / Completed tabs nahi — return koi "baaki kaam" nahi) + View + Cancel.
**Seekh:** (1) **Unsaved child object trap** — `PurchaseReturnLine(invoice_line=line)` banate hi wo `line.return_lines` me chala jaata hai (aur `purchase_return` abhi `None`) → `returned_qty` crash / galat; validation me object nahi, **dictionary** rakho, object jaanch ke baad banao. (2) `(request.form.get('x'), type=int)` — `type=` `.get(...)` ke **andar** hota hai; bahar likha to `SyntaxError` aur **poori app import pe toot jaati hai**; `py_compile` pehle chalao. Id ke liye `type=int`, `float` nahi. (3) **Unapplied migration** hata ke models theek karke dobara bana sakte hain (charges isi se jude); **applied** migration kabhi edit / delete nahi — user ne `upgrade` verify se pehle chala diya, is baar migration sahi thi. (4) Test: `tojson` `₹` ko `₹` likhta hai (toast ke message me); test server template cache karta hai → template badalne par restart; shell heredoc me quotes atakte hain → test / patch scripts Write tool se file me likho. (5) Browser test me 2 bug mile jo server tests me nahi dikhe: negative total par `"− ₹-40.00"`, aur chhota column pill ke baad ellipsis. (6) Sidebar scroll fix (user ne type kiya): `.nav-link.is-active` ko `scrollIntoView({block: "center"})` — Flask ka nahi, browser ka issue tha.
**Known limitations / baad me:** return me Draft / edit nahi (cancel + dobara), stock ghatna aur voucher Inventory / Accounting ke saath, parts me return karne par kul value bill se ₹0.01 upar-neeche ho sakti hai (rounding), PRD sawaal 6 ("return kaise start ho") client ke jawab par badal sakta hai, server error par form ka data nahi bachta (JS common galtiyan pehle pakadta hai).

---

### Decision: Purchase Invoice — design, UX aur seekh (2026-10-08)
> ⚠ **2026-10-14: qty rule (sirf QC-passed ka bill) aur "lot / line select" SUPERSEDED** — client: invoice poori received qty ka, poore GRN / PO ke against. Dekho "Client feedback round 3" upar.
**Date:** 2026-10-08
**Kya (rules):** Bill sirf **QC me pass hui quantity** par, lot (GRN line) wise. `billable = passed − billed`; **Draft + Posted dono "billed" ginte hain** (warna ek lot do bills me chala jaata), **Cancelled / remove kiya hua bill qty wapas chhodta hai**. Ek vendor ka same `vendor_invoice_no` do baar nahi (case-insensitive; Cancelled ko chhod ke) — **route me check, DB unique nahi** (cancel ke baad wahi number dobara chahiye). `tax_type` (intra = CGST+SGST / inter = IGST) vendor ke state vs PO ke delivery-branch ke state se; ek bill ke saare lots same type ke (nahi to "separate bills" error; form me sirf same type ke lots dikhte hain). Rate / discount / tax % bill line par **copy (snapshot)**. Charges Charges Master se, PO jaisa (Add/Minus, charges par GST nahi). Totals **server nikalta hai** (line-wise `round(…, 2)`, browser ka total sirf dikhawa) — JS aur Python ka formula same rakha. Bill ka total negative nahi ho sakta.
**Posting ek hi jagah (`app/purchase_invoices/posting.py`):** abhi sirf vendor ledger (`current_balance += total`, Cr = plus); cancel Posted → reverse; Draft cancel → ledger untouched. Stock ledger / vouchers (Dr/Cr) aane par sirf yahi file badlegi — routes nahi. TDS 194Q baad me (settings chahiye). "Bina PO ke direct invoice" client ke jawab tak nahi (PRD sawaal 5).
**UX decisions:** koi "New invoice" button nahi (auto-flow). "To bill" row ka **Create bill** → panel; usi vendor ke saare billable lots (same tax type), jis GRN ka button dabaya uske lots poori qty ke saath pre-filled, baaki khaali (qty khaali = us lot ko is bill me nahi liya, server skip karta hai). **Draft edit nahi** — cancel + dobara banao (qty free ho jaati hai; simple rakha). Server error par flash + redirect (form ka data nahi bachta) — JS pehle hi qty/required galtiyan pakadta hai. Post par confirm dialog.
**Seekh:** (1) **User ke learning-context ko bhoolna** — `.join()` aur list comprehension bina sikhaye diye the; user ne bola "mujhe flask nahi aata, sikhate hue banana he". Ab: naya concept aaye to pehle samjhao, loop/`continue` jaisa seedha code do (comprehension nahi). (2) `filter(Model.id.desc())` — `desc()` order_by me jaata hai (`OperationalError near "DESC"`); kwarg ka typo (`avtive_nav`) silent hota hai — template me `active_nav` kabhi nahi aata, sirf sidebar highlight jaata hai. (3) **Unsaved objects pe relationship attribute `None` hota hai** (`grn_line_id=` set kiya to `grn_line` nahi bharta) — validation ke liye pehle DB se object lo (`db.session.get`), phir bill me ids daalo. (4) Flask `tojson` non-ASCII (`—`) ko `—` likhta hai — HTML me text dhoondne wale test me ye dhyan rakho (JS me sahi decode hota hai). (5) **Test ka tareeka:** DB copy + Flask test client (`pitest/`), hath se nikale totals (53,800 / 9,684 / +150 / 63,634; 92.49 / 4.62 / 97.11; IGST 1800 / 216 / 2016) — formula test me dobara mat likho, number khud nikalo; har reject case me "kuch save nahi hua + ledger untouched" check; rendered page ka JS `node --check`; browser me create → post → View → cancel. Real DB ko test se kabhi nahi chhua.
**Known limitations / baad me:** draft edit, error par form-data na bachna, TDS 194Q, stock/voucher posting, `Float` → `Numeric` shift (Phase 7 se pehle), Purchase Return (billed qty ko wapas kam karega).

---

### Lessons: Rejection Memo build (user ne type kiya, 2026-10-07)
**Date:** 2026-10-07
**Kya:** Memo auto-create QC ke final submit pe (`rejected_qty > 0`, Draft pe nahi), same transaction me, `db.session.flush()` se QC ka id lekar. Memo me `rejected_qty` snapshot (QC badle to bhi memo ka qty nahi badlega). Memo number `MEMO-year-number` (client confirm karega — PRD Section 15 q14). Memo button sirf `{% if q.memo %}` pe (model backref `memo`, `uselist=False`).
**Do galtiyan jo pakdi gayi (aage dhyan rakhna):** (1) **Ek hi string do jagah alag spelling** — `memo_no` me `Memo-` aur count query me `like("MEMO-...")`. SQLite me LIKE case-insensitive hai isliye chal gaya; PostgreSQL (aage ka plan) me count 0 aata, duplicate number, crash. Prefix ek hi jagah (constant/helper) se lo, ya dono jagah same likho. (2) **User ka free text `innerHTML` me bina escape ke** — reason/remarks me `<img onerror=…>` chal sakta tha. Ab `esc()` + `viewField` me. Naye JS panel me user-text dikhao to hamesha `esc()`.
**Data fix ka tareeka:** purane rows ke liye migration nahi, one-off script (`scratchpad/memo_fix.py`) — `app.app_context()`, sirf galat rows ko chhoona (idempotent), `import _guard` se backup + `ERP_ALLOW_DB_SCRIPTS=1`.
**How to apply:** Purchase Invoice/Return jaise auto-created documents me bhi: same transaction + flush, snapshot qty, status-guard, aur purane rows ka backfill plan.

---

### Decision: RM QC templates (inward QC) — design aur seekh (2026-10-07)
**Date:** 2026-10-07
**Kya:** Har raw material ke apne QC test parameters (`RMQCParameter`: naam, unit label, range min/max ya pass/fail, sort order, soft-delete) — manage hote hain **Raw Material page pe "QC tests (n)" button** ke panel se (naya master page nahi, user ne chuna). Inspect form me lot chunte hi us material ke parameters; har inspection ke parameter-wise result `InwardQCResult` me — **parameter ka snapshot** (naam/unit/min/max) ke saath, taaki template badle to purana result na badle. `passed` **server nikalta hai** (range: limits se, edge values inclusive; pass_fail: lab ka jawab) — browser ke `passed` par bharosa nahi. **Final submit me har active parameter ka result zaroori** (server enforce, sirf JS nahi); draft me adhoora chalta hai. **Parameter fail par sirf warning** (user ka decision): fail + rejected qty 0 → confirm "Submit anyway"; lab ka faisla passed/rejected qty se. Memo `reason` = failed tests + remarks. Client se confirm: PRD Section 15 question 15.
**Seekh (galtiyan jo pakdi gayi):** (1) `py_compile OK` ≠ code sahi — `NameError`/`.item()` vs `.items()`/`unti_label` typo tab pakde jaate hain jab line asal me chalti hai → har naya route browser/test se ek baar chalao. (2) Ek hi function ke teen alag naam ho gaye (`read_qc_result` / `read_qc_results` / `read_qc_parameter_form`) — jo naam def me, wahi call me. (3) Success wala raasta bhi test karo (add route commit ke baad toot raha tha). (4) Naya object `add()` hone par bhi uska many-to-one relationship khaali hota hai; SQLAlchemy 2.0 me `child.parent = x` child ko session me khud nahi jodta — `db.session.add(child)` khud likho. (5) Column length pehli baar sahi (name 100), warna extra migration. (6) Applied migration edit nahi karte — nayi migration (`batch_alter_table`).
**Known limitations (baad ke liye):** draft QC dobara Inspect karne par parameter values prefill nahi hoti (draft ke results DB me hain, form me nahi aate); pass/fail parameter par unit label ka matlab nahi (user ne "Pass/Fail" likha hai, harmless).

---

### Decision: Auto-flow — PO ke baad kisi step me "Add/New" button nahi; har page ka tab = us step ka kaam
**Date:** 2026-10-06
**Kya:** Sirf **PO** naya banta hai ("New purchase order"). Uske baad har step ka kaam pichle step se khud aata hai: PO confirm → GRN page Pending me ("Receive goods") → GRN post → QC page Pending me har lot ("Inspect") → (aage) QC-passed qty → Purchase Invoice Pending me. "New GRN" / "New inspection" buttons hata diye; form sirf row ke button se khulta hai, PO/GRN/line pehle se bhare aur lock. Tabs: har page ka **Pending = us step ka baaki kaam, Completed = us step ka kaam ho gaya** (PO: Draft | confirmed; GRN: POs awaiting goods + Draft GRN | posted GRNs; QC: lots awaiting | results). Ek record agle step pe chala jaata hai, dono pages pe pending nahi rehta.
**Kyun:** User ne kaha: *"jab me naya po banau aur confirm karu to mujhe GRN add na karna pade, wo po grn me pending me ajaye... kisi me add ka option nahi, pichle step se automatic agle step me ajaye"*, aur tabs ke liye *"perticular page stage ke status pe depend"*. GRN record khud (auto) nahi banta — challan/vehicle/received qty/batch maal aane pe hi pata chalta hai, aur ek PO ki kai GRN (partial delivery) ho sakti hain — isliye PO sirf "pending queue" me aata hai, GRN user Receive se banata hai.
**How to apply:** Purchase Invoice / Return banate waqt bhi yahi: koi "New" button nahi, Pending queue pichle step se (Invoice pending = QC-accepted qty jo abhi bill nahi hui). **Khula sawaal (user se poochna jab Purchase Invoice banega):** spec §5 "direct Purchase Invoice without PO" allow karta hai — yeh "no add" rule se takrata hai; exception chahiye ya nahi. Purchase Return bhi kisi pichle step (posted invoice / QC reject) se hi trigger hoga.

---

### Decision: §10.6 = har list pe Pending/Completed tabs; §10.10 = sirf print sign lines
**Date:** 2026-10-06
**Kya:** (1) §10.6 "Pending Action Queue + Completed Register" ka matlab — PO / GRN / Inward QC teeno list pages pe upar 2 tabs: **Pending action** (jin documents pe agla kaam baaki hai) aur **Completed** (kaam khatam). Alag "Pending work" dashboard page nahi. Tab server-side `?tab=pending|completed` se (default `pending`), purane status pills tab ke andar kaam karte rahenge. (2) §10.10 "Created By / Approved By" — login system abhi nahi hai, isliye sirf print template ke neeche khaali **"Prepared by ____ / Approved by ____"** signature lines (haath se sign); DB me koi field nahi. Login (Phase 0) aane par dobara socho. (3) Yeh kaam **Manual Learning Mode** me — user type karega (user ne explicitly chuna, "main likh doon" option mana kiya).
**Kyun:** User ne AskUserQuestion me khud yeh options chune. Client meeting ka detailed text repo me nahi hai, isliye one-line summary ko is design me tod ke confirm karaya. Server-side tab isliye ki memory 2026-09-19 decision kehta hai list filters pehle Flask (`request.args`) se, aur URL bookmark ho sakta hai.
**How to apply:** Tracker Current Focus ke micro-steps `Part2 / PendingTabs / T1..T8`. Status groups tracker me likhe hain — naya status aaye (jaise Purchase Invoice ka) to dono lists me sochna kis tab me jaayega.
**Update (same din, build ke waqt):** (a) QC ka "Pending" = **GRN lines jinka final QC baaki hai**, sirf Draft QC records nahi — warna jab koi draft na ho tab pending tab khaali dikhta jabki lab ka kaam pada hai. Har row pe Inspect button (modal pre-fill). (b) Pills ka JS count ab generic hai (har pill ka `data-label`) — naye list page pe bhi yahi pattern lo. (c) Mode: user ne T1 ke baad bola "tum edit kardo code me test karta hu" → T1–T8 Claude ne likhe; agle feature se pehle phir poochna ki user type karega ya Claude.

---

### Decision: Bug-fix pass ke rules — QC/GRN backend validation, no list-route seeds, scratchpad guard, env-based secrets
**Date:** 2026-10-06
**Kya:**
1. **Inward QC (backend pe enforce):** passed + rejected ≤ GRN line ka received qty; final (non-Draft) result me 0+0 allowed nahi; **ek GRN line ka final QC sirf ek baar** (Draft kitne bhi). Pending-GRN dropdown sirf `Pending QC`/`Partial QC` dikhata hai.
2. **GRN (backend pe enforce):** PO exist kare aur `Open`/`Partial` ho; har line isi PO ki ho; qty > 0; kam se kam ek line. **Over-receipt (ordered se zyada) jaan-boojhkar allowed hai** — form pe sirf warning popup, PO View me "X over the ordered qty" (§10.7). Isko backend pe block mat karna jab tak user na bole.
3. **List routes me auto-seed nahi** (Units KG/GM/PCS, Machine, Work Stage, RM Category hataye) — master data sirf UI se; GET request DB me kuch na likhe.
4. **Edit route `is_active` nahi chhedta** — Active/Stopped sirf Toggle se (RM Category me `is_active = True` force ho raha tha, hataya).
5. **Secrets/config env se:** `ERP_SECRET_KEY` (fallback = purana dev key), `ERP_DEBUG` (`run.py`, default 1 local pe), `MAX_CONTENT_LENGTH` = 10 MB + 413 handler (`/party_documents` → JSON, baaki → flash + redirect). `requirements.txt` ab repo me hai.
6. **`scratchpad/` scripts pe `_guard.py`** — har DB-likhne wali script pehli line pe `import _guard` karti hai; bina `ERP_ALLOW_DB_SCRIPTS=1` ke ruk jaati hai, chalne pe `instance/erp.db.before-script-<time>` backup banta hai. Nayi verify script likho to yehi line sabse upar daalo.
**Kyun:** Analysis me mila ki Inward QC ka har final submit 500 de raha tha (unsaved object pe relationship `None` — **seekhne ka point:** `db.session.add()` ke baad bhi relationship tab tak load nahi hota jab tak flush/commit na ho; isliye related row ko id se khud `Model.query.get(id)` karo). Validation sirf HTML (`min`, `required`) pe thi — CLAUDE.md §5 rule 4 backend pe maangta hai. Scratchpad scripts (`Charge.query.delete()` jaisi) galti se dobara chalti to real master data udd jaata. 5 din ka kaam (19 migrations samet) git me untracked tha — checkpoint commit `f123ede` me save kiya.
**How to apply:** Naye transaction module (Purchase Invoice, Return, Material Issue) me shuru se hi: related row id se load + exist check, qty limits backend pe, status-guard (sirf sahi status wale parent pe child document). Har bade kaam ke baad git commit — "test" ki jagah chhota descriptive message.

---

### Decision: File upload paths hamesha `/` se banao (store karte waqt), `os.path.join` sirf real disk operations ke liye
**Date:** 2026-10-03
**Kya:** Jab bhi koi uploaded file ka **relative path DB mein store** karna ho (taaki baad mein `send_from_directory` se wapas serve ho sake), us path ko seedha `/` se jodo (jaise `'purchase_orders/' + str(po_id) + '/' + safe_name`) — `os.path.join()` **mat** use karo us jagah. `os.path.join()` sirf tabhi use karo jab seedha disk pe real file read/write/save ho raha ho (jaise `folder = os.path.join(UPLOAD_FOLDER, ...)` aur `invoice_file.save(...)`).
**Kyun:** `os.path.join` current OS ke hisaab se separator choose karta hai — Windows pe `\`, Linux pe `/`. Lekin Flask ka `send_from_directory` (aur uske andar `safe_join`) hamesha forward-slash (`/`) rules se path-safety check karta hai, OS chahe jo ho — URL/web-path jaisa, filesystem-path jaisa nahi. Isliye Windows pe save hua backslash-wala path (`purchase_orders\4\test.pdf`) `send_from_directory` ko ek hi ajeeb-naam wali file dhoondne pe majboor karta hai, jo exist nahi karti — 404. User ne khud poocha "Linux VPS pe deploy karne se yeh theek ho jayega?" — jawab: naya data Linux pe sahi banega (kyunki wahan `os.path.join` khud `/` use karta hai), **lekin Windows pe pehle se likha hua backslash data DB ke andar hamesha kharab rahega**, chahe DB file Linux server pe copy kar do — isliye root fix zaroori hai, "bas Linux pe deploy kar denge" kaafi nahi.
**How to apply:** §10.5 (PO invoice upload) mein pehli baar mila, fix kiya (`app/purchase_orders/routes.py`). **Agle file-upload features** (§10.4 Vendor/Customer document upload, §10.8 Unified Procurement Docket) banate waqt yehi pattern shuru se follow karo — stored path hamesha `/`-joined string, kabhi `os.path.join` ka result seedha DB mein mat daalo.

---

### Decision: Product Master = ek screen, teen tables (recipe variant pe)
**Date:** 2026-09-30
**Kya:** Add Product ek hi form, 3 sections. (1) Basic details → `Product` (code, name, category, unit, HSN, tax). (2) Specs → **ek default** `ProductVariant` (`attributes` JSON: alloy grade, thickness, flux %). Alag variant-list UI nahi. (3) Recipe → naya `VariantRecipeItem` (`variant_id`, `raw_material_id`, `line_type` jaise Base Metal / Core Flux, `ratio_percent`). Base metals ka total 100% hona chahiye; flux us 100% ke bahar apna % hai.
**Kyun:** Client flow alloy product hai (Tin 60 / Lead 40 / Flux 2). Purana Product+Variant hataane ki zaroorat nahi — BOM/Sales baad me variant pe hi latke hain. Recipe alag table isliye, taaki percent lines query ho saken. Sales Order pe `qty × ratio%` se RM nikalna, phir Production Order / issue slip — woh Phase 4/6 ka kaam hai, is form ke saath nahi banega.
**How to apply:** Naya product save = Product + 1 variant + recipe lines, ek transaction. Purane multi-variant rows DB me reh sakte hain; naya form unhe nahi banata. Recipe se pehle RM Master pe do optional flags: `is_base_metal`, `is_core_flux` (default False). Dono off chal sakta hai (normal RM). Ek waqt pe sirf ek on — base metal aur core flux saath nahi. Product recipe dropdown mein sirf ticked RM aayenge. `line_type` aur "alag variant-list UI nahi" neeche 2026-10-01 decision se update ho gaye — wahi follow karo.

### Decision: Recipe lines ka exact shape + edit rule (2026-10-01)
**Date:** 2026-10-01 (upar wale 2026-09-30 decision ka implementation detail)
**Kya:**
- Column `line_type` nahi bana. `VariantRecipeItem` pe `ratio_percent` + `is_flux` (Boolean). `is_flux` RM ke `is_core_flux` se copy hota hai save ke waqt.
- Base metals ka total 100%. Flux us 100% ke bahar apna ratio hai.
- Specs fixed Alloy/Thickness fields nahi — wahi dynamic attributes (`attr_key_0[]` / `attr_value_0[]` add product pe; variant modal pe `attr_key[]` / `attr_value[]`).
- Product list pe variant rows rehte hain (expand). Recipe usi table ki child rows hain, alag card nahi. Add Product ek default variant banata hai (`{name}-Standard`, sku `{code}-STD`). Extra variant Add/Edit ab bhi hai.
- Flow check (order qty → kitna material) sirf screen pe hai, save nahi. Unit KG/KGS ho to weight = 1. Warna order qty × weight-per-unit (KG) × ratio/100.
- Recipe edit = us variant ki purani `VariantRecipeItem` rows **hard-delete** karke nayi insert. Variant khud soft-delete rehta hai. Safe hai kyunki koi document abhi in rows ko FK se point nahi karta.
- Aage Sales/Production order pe ratios **copy** honge document pe. Recipe line ki id FK mat banana — master formula badlegi to purana order nahi badlega.

**Kyun:** Client alloy formula (Tin/Lead/Flux) master pe rakhta hai, lekin shipped order ki recipe us din ki honi chahiye. Child rows hard-delete isliye theek hai; business document soft-delete rehta hai.

**How to apply:** `products_add`, `products_variants_add` (naya + deleted-SKU restore), aur `products_variants_edit` recipe save karte hain. Product edit sirf header rakha tha — **2026-10-02 auto-name decision neeche hai, wahi follow karo.** Toggle/delete routes recipe mat chhedo.

### Review pass (Claude, 2026-10-03): 2026-10-01→03 ka saara naya code checked, 4 low-severity findings
**Date:** 2026-10-03
**Kya kiya:** User ne bola "md files check karo fir naye changes review karo" — `git diff --stat` se 27 modified + ~10 naye files/modules dekhe (models, state/vendor-type/payment-term FK migrations, Product Master rewrite, PO Charges+print, naye production_orders module, 9 masters ka auto-code retrofit). Poora samajhne ke baad koi live-breaking bug nahi mila — overall quality pehle se behtar hai (`production_orders_add` mein mid-loop validation-fail pe explicit `db.session.rollback()` — yeh pattern pehli baar dikha, pehle kabhi nahi tha).
**4 findings (sab low severity, koi fix turant zaroori nahi):**
1. Migrations `6af60cd20206` (Product.attributes column) aur `44d8b907efbe` (VariantRecipeItem.product_id column) sirf column add karte hain, **backfill nahi karte** — purane variant-linked recipe rows ka `product_id`, ya purane default-variant ke attributes ka `Product.attributes` mein copy, koi migration nahi karta. Abhi harmless hai (DB mein sirf 1 product hai, id=10, jiska data manually already `product_id` pe fix ho gaya tha) — lekin agar kabhi migrations fresh replay honi padein (naya DB se) to yeh gap real data-loss banega.
2. `warehouses_add` mein ek purana duplicate-code/restore-on-delete branch reh gaya — ab kabhi trigger nahi ho sakta kyunki code hamesha fresh `max_id+1` se generate hota hai (kabhi kisi purane soft-deleted row ke code se match nahi karega). Baaki masters (vendor/customer/rm_category/work_stage/product_category/raw_material) ne yeh cleanly hata diya tha. Sirf dead code.
3. `PurchaseOrder.freight` column + route ka `request.form.get('freight')` abhi bhi code mein hai, lekin naya Add form se `#po-freight` input hata diya gaya (Charges Master replace kar chuka hai) — matlab har nayi PO hamesha `freight=0` save karegi. Purani POs ka freight print/view mein sahi dikhta hai (fallback: `if not po.charge_lines and po.freight`). Dead-but-harmless, bas confirm karna hai ki yehi intended hai.
4. `production_orders_add` ke "extra material" (packaging) lines mein koi check nahi hai ki wahi RM product ki recipe (base metal/flux) mein bhi na ho — double-count ho sakta hai future "total material required" report mein. Abhi low-risk, Material Issue/consumption-report bana hi nahi hai.
**Kyun:** Bade, teji se badalte hue code-base mein periodically ek bahar se verification pass lena — jaisa pehle Phase 1/2/3/4 mockups pe kiya tha — chhoti-chhoti cheezein jo akele module ke andar dikhti nahi, cross-file review se pakड़ी jaati hain.
**How to apply:** Agar aage `products_add`/`products_edit` ya migration scripts dobara chhedo, item 1 yaad rakhna. Item 3 ko resolve karna ho to simplest fix — `PurchaseOrder.freight` column hata do (poora Charges se replace ho chuka hai), ya route se `freight` form-read hata do taaki dead code na rahe.

### Decision: Category field names se product name auto (2026-10-02)
**Date:** 2026-10-02
**Kya:** Product Category pe sirf attribute **field names** (values nahi), order ke saath. Example: Solder Wire → Alloy Grade, Thickness, Flux. Add Product pe category select karte hi wahi inputs dikhen. Name read-only, live: `CategoryName + value1 + value2 + ...` (khali value skip, beech mein ek space). Same generated name dubara save nahi. Extra field product form se add ho to woh name category ki list mein bhi jud jaye. Recipe table attributes ke neeche rehti hai. Values default variant ke `attributes` JSON mein. Code / SKU auto waise hi (`FG-0001`, `{code}-STD`).
**Kyun:** Haath se naam likhne se spelling aur duplicate products bante hain. Spec alag ho to naya product bane, usi product ka doosra variant nahi — naam hi spec hai. User ne 2026-10-02 confirm kiya: screen pe Add/Edit variant nahi chahiye.
**How to apply:** `ProductCategories.attribute_fields` JSON list of strings. `Product.name` user type nahi karta. Attributes aur recipe ab **product** pe hain (`Product.attributes`, `VariantRecipeItem.product_id`). Screen pe variant nahi. Naya spec = naya product.

### Decision: Alag BOM nahi — production order product recipe se (2026-10-02)
**Date:** 2026-10-02
**Kya:** Sales order (baad mein) customer ki finished-goods qty lega. Production order us product ki qty banayega. Material = usi product ki recipe: order qty × (non-KG ho to weight per unit) × ratio / 100. Alag BOM master nahi. Jab document save hoga, ratios us document pe **copy** honge, recipe line ki id FK nahi.
**Kyun:** Recipe pehle se product master pe hai. Doosri BOM screen wahi formula do jagah rakhegi.
**How to apply:** `/production_orders` list + New production order. Save pe `ProductionOrder` aur `ProductionOrderLine` bante hain. Recipe lines pe ratio copy. Extra lines (`is_extra`) packaging ya doosre RM hain — user qty type karta hai, ratio 0. Number `PROD-2026-001`. Status Draft. Sidebar Production order isi pe. BOM link khali hi rahega. Material Issue baad mein. Procurement pehle — client list `development.md` §12, PRD Section 5 mein woh extra points nahi hain.

### Decision: Master code auto, edit pe regenerate nahi (2026-10-01)
**Date:** 2026-10-01
**Kya:** Charges jaisa serial code baaki masters pe bhi, ek-ek karke. Pattern: last row `id + 1`, prefix + 4 digits (`CHG-0001`). Form se code mat lo — route khud generate kare. Edit pe purana code rehna chahiye, naya number mat banao.
**Product:** code auto `FG-0001`. Default variant SKU auto `{code}-STD` (user SKU type nahi karega). Extra variant SKU `{code}-02`, `{code}-03` — us product ki variant rows count karke, deleted rows bhi count, taaki SKU dubara na bane.
**State (2026-10-01 — State Master ban gaya):** code auto `ST-0001` (Charges jaisa last `id + 1`). Lekin **usi State ka GST state code 2-digit (jaise Gujarat = `24`) manual hi rahega** — woh government code hai, serial nahi. Seed migration `fd2c563b95f7` (2026-10-02) se 36 states/UT + GST codes `states` table me bhar diye — Vendor/Customer/Branch ke dropdowns ab isi master se aayenge (hardcoded `INDIAN_STATES` list se nahi).
**Mat auto karo:** Unit (`KG`, `ROLL`), Tax Rate (`GST18`) aur State ka GST 2-digit code — wahan code ka matlab hai, serial nahi. HSN bhi user ka hai, government code hai.
**Kyun:** User ne Charges pe auto code dekh ke sab masters pe wahi maanga. Product code aur variant SKU alag counters nahi — SKU product code se judi rehti hai, warna `FG-0007` ka variant `VAR-0012` ho kar link toot jaati hai.
**How to apply:** Pehle Product (code + dono SKU rules). Phir RM, category, machine, warehouse, vendor, customer. Unit aur Tax Rate chhod do. **State Master is list se alag, chhota master tha** jo 2026-10-01 ko complete hua — Charges jaisa hi auto code, par GST 2-digit manual.

---

### ⚠️ SUPERSEDED (same din baad me) — Product pe GST slab abhi nahi
**Date:** 2026-09-23 (superseded 2026-09-23, neeche naya decision dekho: "Tax Rate Master banega")
**Kya tha:** Product form se hardcoded Tax dropdown hata diya tha, `tax_rate` column unused chhod diya tha, socha tha HSN/Tax master baad me (Sales/GST phase me) banega.
**Kyun ulta hua:** Usi din baad me user Product Master pe kaam karte waqt HSN/tax_rate field ke role ko leke confuse hua — poora tax flow discuss karne ke baad decide hua ki **abhi** (Product Master se pehle hi) chhota Tax Rate Master bana lena better hai, kyunki spec khud rates ko admin-configurable maangta hai (hardcode/unused chhodna galat). Poori reasoning neeche "Tax Rate Master banega" decision me hai — **wahi authoritative hai, yeh entry sirf history ke liye rakhi hai.**

### ⚠️ SUPERSEDED (2026-09-25) — Part 2 backend order = dependency chain
**Date:** 2026-09-21 (superseded 2026-09-25)
**Kya tha:** Backend sequence: Unit → Work Stage → Machine → RM Category → Raw Material → Product Category → Product → **Vendor → Customer** (Warehouse sabse last).
**Kyun ulta hua:** User ne explicit maanga Warehouse ko Vendor se **pehle** banayein — spec khud Warehouse ko Phase-0-level foundation cheez maanta hai (stock/GRN/production sab isi pe depend karte hain), aur tracker.md already Warehouse ko "gap-fill, stock pages isपे depend karti hain" bol chuka tha. Naya order: ... → Product → **Warehouse (+ chhota Branch) → Vendor** → Customer. Poori Warehouse Master reasoning (fields, `warehouse_type` real-world gap, Branch approach) tracker.md ke 2026-09-25 Work Log entry me hai.
**How to apply:** Agla module Vendor Master hai. Customer Master ke baad bhi order dobara confirm kar lena — abhi tak assume hai ki wahi order (Vendor → Customer) rahega.

### Decision: Ledger `current_balance` user-editable nahi; opening edit = sirf delta
**Date:** 2026-09-25
**Kya:** Vendor/Customer ke ledger me `current_balance` **calculated** value hai (opening + transactions), form me uska input kabhi nahi hoga. Opening balance edit hone par `current_balance += (new_signed_opening - old_signed_opening)`. Signed convention: **Cr = plus, Dr = minus**; `current_balance` DB me signed store hota hai, display me `abs` + sign se Cr/Dr.
**Kyun:** User ne Vendor edit banate waqt poocha — dono editable hon to mismatch pakka. Current ko overwrite karne se beech ki purchases/payments ka hisaab ud jaata; opening badle aur current na badle to bhi galat. Delta approach dono problem solve karta hai. Dr↔Cr type badalne par bhi sahi chalta hai (2,000 Dr → 2,000 Cr = +4,000).
**How to apply:** Customer Master me same pattern. Phase 7 me har voucher bhi current ko isi signed tarike se +/- karega. FY close ke baad opening lock hoga (tab correction = adjustment entry). Money columns abhi `Float` hain — accounting shuru hone se pehle `Numeric(12, 2)` pe shift karna discuss karna.

### Decision: Warehouse = logical stock bucket, physical building nahi; Branch abhi lightweight
**Date:** 2026-09-25
**Kya:** (1) `Warehouse.warehouse_type` (RM/WIP/FG/SCRAP/QC_HOLD) enum rakha, lekin ismein ek warehouse-row ≠ ek physical jagah — chhoti company me 1-2 physical sheds ke andar bhi 5 alag "logical" warehouse-rows ban sakte hain (sabka `location` same/blank). Jitne types abhi chahiye utne hi banao (e.g. sirf RM+FG), baaki baad me add kar sakte ho — koi migration nahi chahiye, bas naya row. (2) `Branch` poora master nahi bana — chhota table (name, state, gstin) + Warehouse form ke andar inline "+Add branch" (rename/soft-remove "Manage" wala hissa skip kiya). Poora Branch/Company Master **Phase 0 (multi-tenancy)** me banega jab uski zaroorat aayegi.
**Kyun:** User ne khud sawaal uthaya — real business me shayad 1-2 hi physical warehouse hon, to fixed "1 type = 1 warehouse" assumption galat lagega. Resolution: "warehouse" software me sirf ek stock-tracking label hai, real jagah nahi — yeh QC_HOLD/Scrap jaisi automatic-routing logic (GRN → QC_HOLD → RM, production scrap → SCRAP) ke liye zaroori hai, isliye type hataya nahi, sirf uska matlab clarify kiya. Branch poora master banane se abhi over-engineering hoti (company single-location ho sakti hai), lekin `branch_id` FK schema me zaroori tha (spec ka DB hint) — isliye lightweight version.
**How to apply:** Jab bhi koi naya warehouse banaना ho — user ko yaad dilane ki zaroorat nahi ki "physical jagah = warehouse", bas jitne stock-buckets chahiye utne bana lo. Jab Phase 0 (Auth/Multi-Tenancy) aaye, tab poora Branch Master banega — abhi ke chhote `Branch` table/rows migrate/reuse ho sakte hain.

### Decision: Har module me teaching continue karo, sirf pehle module tak limited mat rakho
**Update 2026-10-08 (user ne dobara yaad dilaya):** teaching me sirf business concept nahi, **Python / SQL / ORM ke concepts bhi** aate hain — `join`, list/dict comprehension, `**values`, `@property`, `round`/`max`. User ne bola: "mujhe python aati hai par flask nahi... ye join ka concept to mujhe pata hi nahi". Rule: aise har construct ko code se PEHLE plain words + user ke apne data ke example se samjhao; ek step me ek hi nayi cheez; comprehension ki jagah seedha `for` loop (CLAUDE.md §4 ka rule); jahan simple Python se kaam chale wahan join jaisi advanced cheez mat lao. Jo code user ne meri snippet se type kiya, maan lo ki use poora samjha nahi.

**Date:** 2026-09-16
**Kya:** Jaise-jaise similar modules (Vendor, Customer, Raw Material) bante gaye, explanation dheere-dheere sirf "kya badla pichle module se" tak simat gaya — asli teaching (kyun aisa design kiya, concept kya hai) kam hoti gayi. User ne yaad dilaya: "explain karo taaki main baad mein manual change kar paau, sikhate rehna, live project learning jaisa."
**Kyun:** User ka core goal shuru se hi yehi hai (development.md Section 0, memory.md ka teaching-style decision) — speed se zyada important hai ki user samjhe. Repetitive-lagne wale modules mein bhi naye concepts hote hain jo explain karne chahiye.
**How to apply:** Har naye module se pehle — agar usme koi genuinely NAYA concept hai (jaise Product Master ke dynamic attributes), usse code likhne se PEHLE plain language mein samjhao: naive approach kyun kaam nahi karega, alternative kya hai, screen pe kaisa dikhega. Sirf "yeh Vendor jaisa hi hai bas X badla" wala terse summary kaafi nahi hai.

---

### Decision: Unit soft-delete = alag flag `is_deleted` (Stopped se alag)
**Date:** 2026-09-19
**Kya:** Toggle Stop = `is_active=False` (Stopped filter me dikhe). Delete = `is_deleted=True` (DB me row rahe, lekin Unit Master list ke teeno filters — All / In use / Stopped — me na dikhe). Hard `db.session.delete` nahi.
**Kyun:** User ne clear kiya deleted rows frontend pe bilkul nahi; inactive/stopped alag concept hai.
**How to apply:** List query hamesha `is_deleted == False` pehle; phir status se `is_active` filter. Delete route sirf `is_deleted=True`.

### Decision: Work Stage master + Machine FK; master list Search/Filter JS OK
**Date:** 2026-09-21
**Kya:** (1) Naya **Work Stage** master (code, name, sort_order, soft status) — Machine pe baad me `work_stage_id` FK dropdown. Free-text work_center hataenge. (2) Chhote masters pe search/filter **client-side JS** OK (Flask `?q=` har click pe zaroori nahi).
**Kyun:** Routing stages se match; FK seekhna; typo/mismatch kam. User ne JS search prefer kiya (fast/easy).
**How to apply:** Mock UI `/work-stages` pehle → model/CRUD → Machine FK. Badi lists pe Flask pagination baad me.

### Decision: Tax Rate Master banega, Product ka tax field FK hoga (not hardcoded/unused)
**Date:** 2026-09-23
**Kya:** Dedicated **Tax Rate Master** (Code, Rate %, Label, Active/Stopped) bana — CRUD complete. Product model ka `tax_rate` (String) field replace hoke `tax_rate_id` (FK → `tax_rates.id`) banega.
**Kyun:** User Product Master pe HSN/tax_rate field samajhne me confuse hua ("GST me SGST/IGST alag hote hain, yeh field kis liye hai") — poora tax flow samjhaya (Product ka tax_rate = sirf SLAB %, CGST+SGST vs IGST split invoice pe customer/vendor state se decide hota hai, spec §1.2.2). Isi discussion me tay hua ki rate hardcode/unused chhodna galat hai — spec ka apna compliance disclaimer likhta hai *"make all thresholds/rates admin-configurable rather than hardcoded."* Isliye upar wala purana "abhi nahi" decision supersede hua.
**How to apply:** Naya module banao to hamesha dependency order follow karo (lookup/master pehle, phir usko FK se use karne wala module) — abhi jaisa Tax Rate Master, Product se pehle bana. Product Add/Edit form me ab Tax Rate dropdown Category/Unit jaisa hi FK-based hoga.

### Decision: Flask-Migrate use karo schema changes ke liye, baar-baar DB delete nahi
**Date:** 2026-09-23
**Kya:** Jab bhi koi SQLAlchemy model field add/remove/change ho (jaise Product ka `tax_rate` → `tax_rate_id`), ab se **Flask-Migrate** (Alembic wrapper) use karenge — `flask db migrate` + `flask db upgrade` — is existing data ko delete kiye bina schema update karega. Tech stack table (`CLAUDE.md` §2) me "DB Layer: SQLAlchemy" ke saath ab implicitly Flask-Migrate bhi shaamil hai.
**Kyun:** Pehle approach tha "`instance/erp.db` delete karo, `db.create_all()` fresh tables bana dega" — yeh kaam karta tha jab masters kam the, lekin ab (Unit/WorkStage/Machine/RmCategory/RawMaterial/ProductCategory/TaxRate — 7 masters test data ke saath) har schema change pe sab test data dobara type karna painful ho gaya. User ne explicitly poocha "baar baar db delete karna sahi option nahi he, koi aur option he" aur step-by-step sikhna chuna.
**How to apply:** Naya field/model badalne se pehle: model change karo → `flask db migrate -m "..."` (autogenerate diff) → migration script check karo → `flask db upgrade` (apply, data safe). `db.create_all()` (`app/__init__.py`) migrations setup ke baad hata diya jaayega — Migrate hi schema manage karega age se.

## Key Decisions

### Decision: Tally export me Stock-in-hand ledger Current Assets me jaata hai (2026-12-23)
- **Kya:** CA ko jaane wali XML me hamara Stock-in-hand ledger Stock-in-Hand group ke bajay Current Assets group me export hota hai.
- **Kyun:** dummy TallyPrime company me test kiya: jab Maintain Inventory chalu ho, Tally Stock-in-Hand group ke ledger ko voucher me nahi leta (Integrate Accounts with Inventory = No karne par bhi nahi). Hamari books perpetual hain (khareed / bikri seedhe is ledger me), to 6 me se 6 voucher (Purchase, Debit Note, Sales, Journals) fail hue; Current Assets me rakhne par sab 9 import hue aur P&L, Balance Sheet, Ratios, Cash Flow, Funds Flow Tally se hubahu mile.
- **Dhyan:** Tally ke Ratio Analysis me ab Stock-in-Hand line 0 aur Quick Ratio / Inventory Turnover hamare se alag aayenge (hamare ERP me stock Stock-in-Hand group me hi hai). Ledger / group ka naam export me LANGUAGENAME.LIST > NAME.LIST > NAME ke saath jaata hai, warna Tally 'Master name is missing' deta hai.

### Decision: Client Wire Soldering ka hi hai; plywood wali Tally company sirf reference (2026-12-22)
- **Kya:** Hardik ne bataya: laptop par jo TallyPrime data hai (plywood client ki companies, jaise Jay Gurudev) wo sirf asli Tally kaisa dikhta hai ye dekhne ke liye laya gaya. Hamara client **Wire Soldering** hai aur uske paas abhi koi Tally nahi; hum uska Tally-jaisa system ERP me bana rahe hain.
- **Kyun likha:** laptop wale Claude session ne ise galat client ka mismatch samajh kar flag kiya tha; aage koi ise dobara na uthaye.
- **Dhyan:** plywood company me kuch badalna / import nahi; test sirf alag dummy company me.

### Decision: Step 1-8 live deploy ho gaya (2026-12-22)
- **Kya:** Hardik ke kehne par main push + live deploy (`scripts/deploy_update.sh`, 11 migrations) + live Accountant permissions. Live HEAD `cab4df1`, DB `e8c3a7d1b9f2`.
- **Dhyan:** live Python 3.9 hai, isliye poora `requirements.txt` wahan install nahi hota (alembic 1.20 wagairah 3.10+ maangte hain); sirf naya `segno==1.6.6` alag se install kiya. Deploy script pip install nahi karti.
- **Dhyan:** server GitHub par commit bhi karta hai (`ivnewvpsserver`); deploy se pehle `git fetch` karke merge karna padta hai warna push reject hoga.

### Decision: Accountant role ko Vendors / Customers Edit + Quotations View (2026-12-22)
- **Kya:** Hardik ke kehne par local DB me Accountant role me `vendors` = 2, `customers` = 2, `quotations` = 1 joda.
- **Kyun:** Tally se party ledger banane par Vendor / Customer row bhi banti hai, uske liye Edit chahiye; Quotations View se Tally ki Quotation screen khulti hai.
- **Dhyan:** Role permissions DB me hain (git me nahi), isliye live par Administration > Roles se alag se lagani hain.

### Decision: Session ab Hardik chala raha hai (2026-12-22)
- **Kya:** Tally Step 1-8 ka zyada kaam Jeel ke prompts se hua; Hardik ne shuru me laptop access, diff check, md aur checklist banwayi thi. Ab Hardik khud command me hai.
- **Kyun likha:** purani history me prompt ka andaaz do logon ka hai; yaad rakho ki faisle project ke hain, kisi ek ke nahi.

### Decision: Cash Flow aur Ratio Analysis sirf voucher_entries se, Contra net (2026-12-22, 8.5)
- **Kya:** `tally_reports.cash_flow` har voucher ka cash/bank net (Dr - Cr) dekhta hai: + = inflow, - = outflow, isliye Contra na aamad na kharch. `ratio_analysis` Balance Sheet (date_to tak) aur P&L (period) ke wahi aankde use karta hai; Debt/Equity me equity = Capital Account + ab tak ka profit (Balance Sheet jaisa).
- **Kyun:** Alag hisaab banane se Balance Sheet se mel nahi khata; ek hi source rakha. Contra ko inflow ginne se cash flow phool jaata.
- **Dhyan:** Funds Flow nahi banaya. Ratio ki list Tally ke Principal Groups jaisi hai, client ne alag formula nahi diya.

### Decision: Branch ka hisaab = Tally jaisa ledger + Group Summary jaisi report, nayi table nahi (2026-12-22, 8.4)
- **Kya:** Branch = "Branch / Divisions" group ka ledger. `/tally/r/branches` ek report hai jo `TR.group_summary` ko Given / Returned / Balance ke naam se dikhati hai. Bhejna = Payment (Dr), wapas = Receipt (Cr).
- **Kyun:** Client ki maang (G7) ek line ki thi aur Tally me ye aise hi hota hai (Tally ka Branch / Divisions group). Isse paisa ledger me hi rehta hai, Trial Balance / Balance Sheet / XML export apne aap sahi rehte hain.
- **Dhyan:** Ye ERP ke `Branch` master se juda nahi hai. Agar client wahi Branch master chahe to ledger ko usse jodna padega.

### Decision: Entry verify = sirf nishaan, Vouchers Edit wala kar sakta hai, Alter par nishaan hat jaata hai (2026-12-22, 8.3)
- **Kya:** `vouchers.verified_at` + `verified_by_id`. User ne 2 sawalon par chuna: (1) sirf nishaan + filter, reports / Alter par rok nahi; (2) verify wahi kare jiske paas Vouchers ka Edit hai (maker-checker alag nahi). Ek chhota fark: voucher Alter hote hi nishaan hat jaata hai.
- **Kyun:** Client chahta hai ki accountant entries check karke "verify" mark kare (G6). Maker-checker ka rule client ne nahi maanga, isliye naya haq nahi banaya. Alter par nishaan na hatta to badli hui entry galat "checked" dikhti.
- **Dhyan:** Agar client baad me "jisne entry daali wo apni verify na kare" maange to `app/tally/verify.py` me `created_by_id` ka check jodna hai.

### Decision: Tally XML export = zip of masters + vouchers, ledger Dr / Cr only (2026-12-22, 8.2)
- **Kya:** `app/tally/export_xml.py`. Dr amount minus + ISDEEMEDPOSITIVE Yes, Cr plus (Tally ka niyam). Sirf user ke banaye groups jaate hain (system group Tally me pehle se hain; naam ka farak `TALLY_GROUP` me). `Credit note` / `Debit note` ka naam Tally jaisa, `Opening` = Journal. Company ka naam file me nahi, taaki CA ki chalu company me import ho.
- **Kyun:** Client ko CA ko aisi file deni hai jo unke Tally me khule (F4). Tally ka backup hum bana nahi sakte, XML bana sakte hain (9 Dec ka "XML abhi nahi" ab client ki maang par palta).
- **Dhyan:** Asli TallyPrime me abhi test nahi hua; bill-wise aur stock item nahi jaate. Voucher ya ledger ka naya field ho to yahan bhi jodna hai.

### Decision: CA login = alag user type nahi, sirf role + "Access ends on" tareekh (2026-12-22, 8.1)
- **Kya:** `users.access_until` (Date, khaali = seema nahi). `User.access_ended()` login (`app/auth/routes.py`) aur har request (`_load_user` in `app/auth/setup.py`) me dekha jaata hai. View-only ke liye naya code nahi: custom role me sirf View level (guard POST ko Edit maangta hai).
- **Kyun:** Client ko CA ke liye sirf-dekhne wala login chahiye jo tareekh par apne aap band ho (F3). Naya "CA" user type banane se rights ka ek aur raasta ban jaata; role se wahi kaam hota hai.
- **Dhyan:** Admin / Developer par tareekh nahi (`_access_until` in `admin_users.py`). Nayi tareekh aaj ya aage ki; turant band karna ho to Deactivate. Naya user-picker likho to `service.pickable_users_query` hi use karo (expired wahan se bahar hai).

### Decision: Cheque Register ka data alag table me, bank ledger par (2026-12-22, 7.6)
- **Kya:** Cheque no. / date `voucher_instruments` table (`app/models.py`) me, ek voucher ka ek cheque, bank ledger ke saath; hisaab `app/accounts/instruments.py`. Screen par sirf single-entry Payment / Receipt / Contra me, jab Account `Bank Accounts` group ka ho (Cash par nahi). Double entry (Ctrl+H) me alter karne par purana cheque waisa hi rehta hai.
- **Kyun:** Client ke Tally me Cheque Register bhara hai (cheque ki entry wo karte hain). Transaction Type list (ATM, UPI ...) nahi banayi: sirf cheque no. / date, kyunki baaki mode ERP ke Payment Modes master me hain (rule: fixed list nahi).
- **Dhyan:** Payment me same bank + same cheque no. dobara refuse (apni chequebook); Receipt me nahi (customer ke alag bank ke cheque no. mil sakte hain). ERP Receipt / Payment register me tab aate hain jab payment mode ka naam "cheque" jaisa ho (master ka naam dekhte hain, id fixed nahi).

### Decision: 7.5 Rang = Nrupex brand rang rahenge, voucher type ke rang sab voucher par (2026-12-17)
- **Kya:** Checklist ke 7.5 "Rang aur dikhne ka tareeka" par user ne poocha-jaane par chuna: Nrupex ke rang hi rahein (9 Dec ka faisla), sirf adhoora look poora ho. Isliye Sales / Purchase / Credit Note / Debit Note screen par bhi voucher type ka apna rang (badge + halki screen), Contra / Payment / Receipt / Journal jaisa.
- **Kyun:** Galat voucher type me entry na ho. Asli Tally ke peela / hara rang ya Settings me rang chunna **nahi** banaya (user ne chuna nahi).
- **Dhyan:** Naya voucher screen banao to `page_css` me apna alag badge + screen rang do.

### Decision: Bhari hui entry par Go To screen ko upar parat (iframe) me kholta hai (2026-12-16, 7.4)
- **Kya:** Entry screen `Tally.dirty` function deti hai; `Tally.visit(url)` (`app/static/js/tally.js`) bhara hua data ho to Tally screen iframe me upar kholta hai, ERP page ho to pehle poochta hai. Parat me Gateway par pahunchna = parat band.
- **Kyun:** TallyPrime me Go To se report dekhkar usi entry par laut aate hain; page badalne se entry chali jaati thi.
- **Dhyan:** Nayi entry screen banao to `Tally.dirty = function () { return dirty; };` zaroor lagao (`Tally.form` khud lagata hai). Screen badalne ke liye Go To / menu me `location.href` nahi, `Tally.visit`.

### Decision: Sirf wahi keys jinke peeche feature hai; report me line chhupana sirf dekhne ke liye (2026-12-16, 7.3)
- **Kya:** Client ki list (`tally_study_notes.md` section 14) me se column / exception / save view / post-dated wali keys nahi banayi. Ctrl+R / Ctrl+F lines sirf screen par chhupate hain; totals aur Excel poori report ke. Ctrl+F1 par Tally ka 'button help' nahi, saari keys ki list.
- **Kyun:** Khaali key se accountant atakta; screen ke filter se hisaab ka total badalta to galat report ban sakti.
- **Dhyan:** Nayi key jodo to `HELP` list (`app/static/js/tally.js`) me bhi likho. Dynamic list wale khaane par 'khaali + Enter = list khatam' likho to `!T.lookupMoved()` zaroor lagao. Space jaisi akshar wali key `T.keys` me mat daalo (khaane me type nahi hoga).

### Decision: Upar ki patti me sirf chalne wali cheezein; database download nahi (2026-12-16, 7.2)
- **Kya:** Patti TallyPrime ke kram me. Data menu me abhi sirf Audit Log (Developer). Software se poora database download karne ka button nahi banaya, kyunki usme saara data aur password hash hote hain — user se pooche bina nahi.
- **Kyun:** Khaali / jhooti line se accountant atakta; backup ka faisla user ka hai.
- **Dhyan:** Naye screen par button chalu karne ke liye bas `Tally.keys["alt+e" / "alt+m" / "alt+p"]` lagao; `Tally.paintTop()` button khud jagata hai (alag click listener mat lagao).

### Decision: Gateway asli TallyPrime jaisa, hamari extra cheezein andar ke menu me (2026-12-16, 7.1)
- **Kya:** Gateway par sirf wahi lines jo client ke Tally me hain. Jo report / screen abhi bani nahi (Ratio Analysis, Cash Flow, Bharat Connect) uski khaali line nahi lagayi. Vouchers menu ab Invoices / Purchase / Returns ke Edit wale ko bhi khulta hai (andar har line ki apni permission).
- **Kyun:** Client ka accountant Tally ki jagah se hi cheez dhoondhega.
- **Dhyan:** Naya Tally screen banao to use `app/tally/routes.py` ki sahi list me jodo, warna menu aur Go To dono me nahi aayega.

### Decision: e-Invoice portal se haath se, QR `segno` library se (2026-12-15, 6.5)
- **Kya:** IRN, Ack No., Ack Date, Signed QR text `sales_invoices` par save; QR print ke waqt banta hai. User ne `segno` (PyPI, pure Python) install karne ko haan kaha. Koi GSP / GST API nahi.
- **Kyun:** QR text se hi banta hai to print saaf hota hai, aur aage software se IRN aane lage to yahi field kaam aayenge.
- **Dhyan:** Jaanch `app/sales_invoices/einvoice.py` me. Ack / QR bharne ke baad IRN sirf e-Invoice screen se badalta hai (dispatch screen se nahi). QR ka sarkari signature verify nahi hota.

### Decision: Share (Alt+M) user ke apne mail app / WhatsApp se, server kuch nahi bhejta (2026-12-15, 6.4)
- **Kya:** `mailto:` aur `wa.me` link, party ka e-mail / mobile aur message pehle se bhara. File haath se judti hai.
- **Kyun:** Company ka mail password, paid WhatsApp API ya PDF banane wali library nahi chahiye, aur bahar koi cheez user ke Send dabaye bina nahi jati.
- **Dhyan:** File ke saath apne aap bhejna chahiye ho to pehle user se: kaunsa mail account (password `.env` me user khud dale) aur PDF library (stack change). Message `app/tally/share.py` me banta hai.

### Decision: Tally jaisa Tax Invoice doosra format hai, letterhead print default hi rahega (2026-12-15, 6.3)
- **Kya:** `/invoices/<id>/print?format=tally` alag template; bina `format` ke purana Nrupex letterhead print. Tally view se Alt+P Tally wala kholta hai. Consignee = Buyer (alag ship-to data nahi). Company naam / GSTIN: Tally ke "GST Details" me bhara ho to wahi, warna letterhead wali values.
- **Kyun:** Chalu print ko bina pooche nahi badla. Default badalna ho to user se poochh kar `invoices_print` me ulta karo.
- **Dhyan:** HSN / GST ka hisaab `accounts/gstr1.py` se hi aata hai, bill me alag se calculation mat likho. Company ka letterhead ab do jagah hai (`templates/print_base.html` aur `sales_invoices/tax_invoice.py`), badle to dono badlo.

### Decision: Excel export report ke page se hi banta hai (2026-12-15, 6.2)
- **Kya:** `?export=xlsx` par `app/tally/export.py` wahi report page padh kar Excel banata hai (`tally_bp` ka after_request). Har report ka alag export code nahi. PDF = browser print ka "Save as PDF".
- **Kyun:** Figures screen aur file me kabhi alag nahi honge, permission wahi rehti hai, naya report apne aap export hota hai. **Dhyan:** report me raqam wale cell par class `n` rakho (tabhi Excel me number banega); screen-only cheez par `no-print` ya `no-export`.

### Decision: Report print browser se, alag PDF banane wali library nahi (2026-12-15, 6.1)
- **Kya:** Tally view ki reports me Alt+P = `window.print()`, layout `tally.css` ke `@media print` se. PDF ke liye print dialog ka "Save as PDF". Tally wala Title / Printer / Copies ka dabba nahi banaya, wo browser ka dialog deta hai.
- **Kyun:** Nayi library nahi chahiye, aur jo screen par hai wahi figures chhapte hain. Naya screen-only link / madad ki line banao to us par `no-print` class lagao.

### Decision: Pichhla rate Posted bill se, margin sirf Profit permission wale ko (2026-12-14, 5.9)
- **Kya:** Tally Sales voucher me item ke neeche pichhle bill ka rate (pehle isi party ka), Alt+L par 5 + 5 bill. Quotation ka rate nahi ginte, sirf Posted bill. Margin % wahi hisaab jo Stock Summary F7 ka (`invoice_parts` / `cost_of`), aur `profit` View ke bina browser ko bheja hi nahi jaata. Is screen ke data se line ki `cost` bhi hata di.
- **Kyun:** Client: "bechte waqt dikhe ki pichhli baar kis rate / margin par diya tha". "Diya tha" = jo bill hua. Margin se cost ka andaza lagta hai, isliye server par hi rokna.

### Decision: Tally view me PO / Quotation sirf dekhne ke liye, permission ERP wali (2026-12-14, 5.8)
- **Kya:** Gateway ke "Purchase Orders" / "Quotations (Sales Orders)" ab Tally jaise register + order screen kholte hain (`app/tally/orders.py`), ERP ke page nahi. Koi button / form nahi. Permission wahi `purchase_orders` / `quotations` ka View; koi nayi permission key nahi. Total model ke `summary` se (print wala), cancelled / rejected Grand Total me nahi. Cost / margin nahi dikhate. Quotations ki hotkey O.
- **Kyun:** Client ka niyam: PO aur Quotation Tally se nahi banenge, accountant bas dekhe. Gateway par Q = Quit hai, isliye Q se Quotations khul nahi sakta.
- **Dhyan:** Accountant role ke paas Quotations ka View nahi hai (local data); Admin de tabhi dikhega. Delivery Note / Receipt Note abhi ERP page par hi.

### Decision: Cash/Bank Books me Bank OD aur sub-group bhi, voucher ka niyam nahi badla (2026-12-14, 5.7)
- **Kya:** Report Cash-in-hand, Bank Accounts, Bank OD A/c ke saare ledger (sub-group samet) dikhati hai. Payment / Receipt / Contra ka `is_cash_bank` niyam pehle jaisa hai: sirf seedhe Cash-in-hand / Bank Accounts wala ledger bank maana jata hai.
- **Kyun:** Asli Tally ki Cash/Bank Books me ye teeno group hote hain. Voucher ka niyam badalna 5.7 ki maang me nahi tha.

### Decision: Tally stock value aur F7 Consumption me fixed cost shamil (2026-12-14, 5.6)
- **Kya:** Stock Summary me Finished goods / Review stock ki value = material + fixed cost. F7 (Show Profit) ka Consumption bhi material + fixed, abhi ke rate par, ERP ke Sales > Profit jaisa. F7 ke liye Profit permission bhi chahiye.
- **Kyun:** Books me fixed cost output ke waqt Stock-in-hand me judta hai aur bikri par COGS me jaata hai (`app/accounts/fixedcost.py`). Sirf material lene se stock Balance Sheet se kam aur profit zyada dikhta.
- **Dhyan:** Credit note par books sirf material stock me wapas daalte hain (fixed COGS me rehta hai), aur divert wale batch par ERP ka Sales > Profit fixed cost alag nikalta hai. Ye dono purane vyavhaar hain, 5.6 me nahi badle.

### Decision: Tally Stock Summary stock movements se banti hai, ledger se nahi (2026-12-14, 5.5)
- **Kya:** Quantity aur value `stock_movements` + `fg_movements` + Review (hold) stock se. Godown ke beech ke transfer / issue / QC nahi ginte. Alag unit ki quantity kabhi nahi judti. Tally ke "Stock Group" ki jagah hamari category (database se).
- **Kyun:** Tally jaisa quantity + rate + value, item aur mahine tak drill, sirf movements se milta hai. Stock-in-hand ledger sirf rakam rakhta hai.
- **Dhyan:** Books me stock purchase bill par judta aur sales invoice par ghatta hai, movements me GRN aur dispatch par. Isliye dono me farak ho sakta hai; report ke neeche wo ledger balance likha aata hai. FIFO wahi ERP wala.

### Decision: Tally view ke Outstandings ledger se bante hain (2026-12-14, 5.4)
- **Kya:** Tally view ke Bills Receivable / Payable `ledger_bills()` (party ledger + bill-wise, "As on" tak) se bante hain, ERP ke `app/aging` / `app/payables` se nahi. Wo ERP pages jaise the waise hain.
- **Kyun:** Ledger ka F5 aur ye report ek hi hisaab dikhayein, total Sundry Debtors / Creditors ke balance se mile, aur purana saal chunne par sahi rahe.

### Decision: Ledger bill-wise "As on" tareekh se hisaab (2026-12-14, 5.3)
- **Kya:** Bill-wise me sirf us tareekh tak ke bill, payment aur return ginte hain. Jo balance kisi bill / ref par nahi hai wo "On Account" line. Gateway hotkey: D = Display, K = Day Book (TallyPrime jaisa).
- **Kyun:** Purana saal chunne par (Alt+F2) screen us din jaisi dikhe, aur jod hamesha ledger balance se mile. Client Tally ke D-A-L raaste ka aadi hai.

### Decision: Alt+F2 ka Current Period session me (2026-12-14, 5.2)
- **Kya:** Alt+F2 se chuna period login session me (`session["tally_period"]`), database me nahi. Chalu saal chuno to choice hat jaati hai (aaj tak). F2 = sirf us report ka period (URL).
- **Kyun:** Har user apna saal dekhe, ek ka badlav doosre par na pade; login par hamesha chalu saal se shuru, taaki purane saal me atka na rahe.

### Decision: Balance Sheet detail = Alt+F1, stock band (2026-12-14, 5.1)
- **Kya:** Default view pehle jaisa (Condensed). Alt+F1 = Detailed (`?detail=1`), sab ledger khule, par Stock-in-hand ke andar nahi. Do-taraf sheet me Left / Right arrow se taraf chunte hain.
- **Kyun:** Client: bank ko dene layak detail me har party / bank / loan dikhe, stock band rahe. Alt+F1 asli TallyPrime ki key hai.

### Decision: Saal ki GST report = GSTR-1 / 3B ki hi lines ka jod (2026-12-14, 4.3)
- **Kya:** GST Annual Computation alag hisaab nahi lagata; `gstr1.build` aur `gstr3b.purchases` ko poore FY ke liye chalata hai, upar se Input / Output GST ledger se milaan dikhata hai. Output screen + Excel; GSTR-9 portal JSON nahi banaya.
- **Kyun:** Saal ki report aur mahine ki return kabhi alag na bolein; client ki zaroorat auditor ko dene layak report hai, GSTR-9 filing CA karta hai (puchhna baaki).

### Decision: GSTR-2B = portal se download ki file upload, asli file se jaanch baaki (2026-12-14, 4.2)
- **Kya:** File upload (JSON / zip), GSP paid service nahi. Ek mahine ki ek chalu file (dobara upload = purani is_deleted). Milaan har baar saari files se live hota hai, kuch "reconciled" flag save nahi karte.
- **Kyun:** Paid service ka faisla client ne nahi kiya; live milaan se bill sudharte hi report sahi ho jaati hai. GSTN ka official schema nahi mila, isliye parser samajh na aane wali file ko mana karta hai; client ki asli 2B file milte hi field naam pakke karne hain.

### Decision: GSTR-3B = GSTR-1 ke sales + Posted purchase bill ka ITC (2026-12-14, 4.1)
- **Kya:** 3.1 / 3.2 `gstr1.build` se hi. ITC bill ki tareekh wale mahine me (debit note ghatata hai, 4B me nahi); 3B "Filed" mark ke baad aaya bill agle khule mahine me. 3B filed mark se pehle GSTR-1 filed zaroori. Haath ke Input GST voucher ITC me apne aap nahi judte.
- **Kyun:** Dono return alag na bolein; file kiye ank baad me na badlein; haath ke voucher me ITC ka haq (jaise 17(5) wala kharcha) software tay nahi kar sakta, accountant kare. Set-off / cash payable portal karta hai, isliye hum sirf farak dikhate hain.

### Decision: HSN se GST rate = apni HSN list, sirf form me chunna (2026-12-14, 3.7)
- **Kya:** `hsn_rates` table user bharta hai; Product / Raw material form me HSN likhte hi Tax rate dropdown chunta hai. Server par ya purane item / bill me apne aap kuch nahi badalta. Alag rate wale item list me sirf dikhte hain.
- **Kyun:** Sarkari HSN rate badalte rehte hain, isliye code me hardcode nahi aur koi paid service nahi. Rate chupke se badalna = galat bill ka khatra; user save se pehle dekh leta hai. Tareekh wale badlav GST Rates (3.6) se hi.

### Decision: Opening stock aur packing box ab accounts me bhi (2026-12-10)
**Kya:** Opening stock Post = Dr Stock-in-hand, Cr Opening Balance Adjustment. Dispatch ke box = Dr "Packing Material Expense" (naya system ledger, Direct Expenses), Cr Stock-in-hand. Raqam hamesha stock movement rows se; document cancel = voucher ulta.
**Kyun:** Walkthrough me books ka stock 18,600 tha aur inventory 22,115 - ye do jagah stock badalta tha par accounts ko khabar nahi hoti thi.
Stock adjustment approve = maal kam to Dr "Stock Adjustment" (naya system ledger, Indirect Expenses) / Cr Stock-in-hand; zyada to ulta.
**Dhyan:** Koi naya raasta jo stock ki VALUE badle to saath me voucher bhi banna chahiye.

### Decision: Point 10 — Dispatch "All-in-One" documents panel (pehla round)
**Date:** 2026-12-09
**Kya:** Challan par ek Documents page: Challan, Tax Invoice, Packing List, Transport Bilty, TC Reports + har ek par Print / Mail-WhatsApp / Courier checkbox (sirf checklist, app bhejti nahi) + "Print all ticked". Invoice yahin se bana sakte hain (quotation ke rate, loss ho to Waiting approval). LR no, e-Way no, IRN haath se (user ka faisla: abhi sirf format / number fields, asli GST API baad me alag project). Dispatch Approval step (100 ya 125) user ne **baad me** bola. Sticker symbol Point 12 ke saath.
**Kyun:** Accountant ko ek hi entry se saare papers; har gaadi ke saath TC nahi jaati isliye per-document tick.
**Dhyan:** Invoice yahan se banane ke liye `invoices` page ka Edit chahiye (guard_map override), sirf Dispatch ka Edit kaafi nahi. Invoice me rate / discount badalna ho to Invoices screen use karo.

### Decision: Tally ka poora kaam web me hi, asli Tally se jodna NAHI
**Date:** 2026-12-10
**Kya:** Client demo ke baad: abhi ka web Tally unke hisaab se 60-70% hai, unhe poora chahiye. Accountant sab kuch web ke Tally se hi kare (ledger / group, vendor poori detail ke saath wahin se add, taxation, bill-wise, Tally jaise format, GSTR-1, GSTR-3B aur baaki). ERP aur Tally screens me cheezein do jagah dikhen to chalega. AI ne asli TallyPrime se integration suggest kiya tha, user ne mana kiya.
**Kyun:** Client ki maang.
**Aage:** Client ki recording + unke spare laptop ka TallyPrime Silver (client ne add / edit / delete sab ki izaazat di) dekh kar feature list (hai / nahi hai) banani hai, user approve kare, phir ek-ek module.
**List ban gayi:** `tally_client_requirements_2026_12_10.md`. Naam: **Pradeep bhai = client**, Ketanbhai = unke accountant, Ronak sir = hamare team lead. Client ke usool: vendor / customer Tally se bhi (balki wahin se) add hon, PO / Quotation Tally me sirf dekhne ke liye, GST (GSTR-1, 3B, 2B) sabse zaroori.

### Decision: Bill-wise me Tally ke chaaro "Type of Ref"
**Date:** 2026-12-11
**Kya:** Receipt (customer) / Payment (vendor) me Agst Ref, New Ref, Advance, On Account. Agst Ref hi bill ka baaki ghatata hai. New Ref / Advance sirf naam (ek party me naam dobara nahi) ke saath save hote hain aur hisaab me "advance" hi gine jaate hain. On Account database me store nahi hota (voucher amount minus refs).
**Kyun:** Client ke asli TallyPrime me yahi popup hai. Purana advance logic (`billrefs.advance_total`) waisa hi sahi rehta hai.

### Decision: Voucher Delete Tally jaisa (Alt+D)
**Date:** 2026-12-11
**Kya:** Haath ke voucher (Payment / Receipt / Journal / Contra) Delete ho sakte hain: har list, report aur balance se gayab (Cancel kiya hua ho to uska reversal bhi saath). Asli me row nahi mit-ti: voucher `status='Deleted'`, number dobara istemal nahi hota, purani lines `voucher_edit_log` (action "Deleted") me bachti hain. Bill / invoice wale auto voucher yahan se delete nahi hote.
**Kyun:** Hardik: "jaisa Tally me hota hai waisa rakhna". "No hard delete" niyam bhi bana rehta hai.

### Decision: Sales voucher type ek database master hai, hisaab sabka ek
**Date:** 2026-12-14
**Kya:** `sales_voucher_types` (Sales, Bill Sales, Cash Sales, GST Sales, Local Sales = client ke TallyPrime ke naam). Type sirf naam aur bill number series (khaali prefix = common INV) badalta hai; posting / GST ledger sabme same. Band karte hain (`is_active`), delete nahi; kam se kam ek chalu. Voucher.voucher_type "Sales" hi rehta hai, type invoice par (`sales_invoices.sales_type_id`).
**Kyun:** Niyam "no hardcoded list"; reports aur Trial Balance ko chhede bina Tally jaisa F8.
**Baaki sawaal (client se):** har type ki alag number series chahiye ya nahi, aur kya Cash Sales me party cash honi chahiye.

### Decision: GST ledger rate ke hisaab se, zaroorat par apne aap
**Date:** 2026-12-14
**Kya:** Posting "Output / Input CGST 9%" jaise ledger me (system ledger, `system_key` "output_cgst_9"). Pehli zaroorat par banta hai; usi naam ka haath se bana ledger ho to wahi apnaya jaata hai. Purane "Output CGST" jaise ledger aur purane voucher waise hi hain.
**Kyun:** Client ke TallyPrime me rate-wise GST ledger hain. Posted voucher dobara nahi likhte.

### Decision: GSTR-1 me amendment "Mark as Filed" se pehchante hain
**Date:** 2026-12-14
**Kya:** Mahina "Mark as Filed" (app_settings `gstr1_filed_YYYY-MM`) hone ke baad cancel hua bill agle bina-file mahine ke Amended table me, aur purani tareekh ka naya bill agle mahine ke normal table me note ke saath. File hue mahine ke total nahi badalte. B2C Large seema: Rs 1,00,000 (Aug 2024 se), pehle 2,50,000.
**Kyun:** ERP me bill edit nahi hota, sirf cancel aur naya; TallyPrime bhi filed mark se hi amendment alag karta hai.

### Decision: Company ki GST detail app_settings me, ek hi registration
**Date:** 2026-12-14
**Kya:** Company ka GSTIN, legal name, state, registration type aur GSTR-1 periodicity Tally view ki "GST Details" screen se `app_settings` me save hote hain. GST returns yahin se padhenge. Print templates ka likha hua GSTIN is se nahi badalta.
**Kyun:** Code me GSTIN hardcode nahi karna; company ki ek hi registration hai, alag table ki zaroorat nahi.

### Decision: Tally ka Stock Journal sirf dekhne ke liye
**Date:** 2026-12-14
**Kya:** Tally view me Stock Journal ERP ke Production Output se apne aap banta hai; Tally se haath ki entry nahi. Wastage = scrap + process loss (rework alag).
**Kyun:** Hardik ne chuna. Do jagah stock entry se ERP ka production aur stock alag-alag ho sakte the.

### Decision: Party (vendor / customer) Tally se bhi banta hai, ek hi list
**Date:** 2026-12-11
**Kya:** Tally ke Ledger Creation se Sundry Creditors / Debtors (ya unke sub-group) me ledger banane par ERP ki Vendor / Customer row bhi banti hai; ERP ke Vendors / Customers form bhi chalte hain (button band nahi kiya; client chahe to baad me). Nayi Tally detail (mailing name, pincode, credit period, bill-by-bill...) `ledgers` table par, baaki pehle jaisi vendors / customers table par. Same naam, GSTIN ya mobile dobara nahi (GSTIN / mobile vendor aur customer ke beech chal sakta hai). Delete = chhupana (soft), hard delete nahi.
**Kyun:** Client chahta hai accountant sab Tally se kare; do alag list banane se data bikharta.
**Dhyan:** Tally se party banane / badalne ke liye `chart_of_accounts` Edit ke saath `vendors` / `customers` Edit bhi chahiye (sirf screen ke raaste permission na badhe). "Place of supply" abhi sirf save hota hai, GST ka hisaab party ke State se hi hota hai.

### Decision: Point 14 - Sales + Accounts exact Tally replica (shuruaat)
**Date:** 2026-12-09
**Kya:** Client ka sakht kehna: unka employee Tally ka aadi hoga, isliye Accounting aur Sales ka UI, UX, format, functionality, flow sab exact Tally jaisa (custom format nahi). Abhi ka Sales + Accounts code branch `old-sales-accounts-module` me backup (commit ede6eac, push ho gaya). Pehle audit (`tally_audit_2026_12_09.md`), phir flow discuss, phir steps (T0-T7), har step asli Tally se verify karke.
**Kyun:** Accountant badle to Tally ki aadat ki wajah se naye system me seekhne ka time na lage.
**Dhyan:** A1-A7 accounts pehle se bane hain (voucher engine theek hai), par audit me bade gap: invoice alag document hai voucher nahi, voucher alter nahi, financial year nahi, bill-wise line par nahi, current_balance 44 jagah, P&L / BS do-taraf nahi, COGS auto-post Tally jaisa nahi, keyboard-first UI ke liye bada JS (CLAUDE.md sec 2 ka apwaad, izaazat chahiye). Quotation, cost-loss lock, Profit page Tally ke bahar bane rahenge (business rule).

### Decision: Point 14 - Tally replica ke 8 faisle
**Date:** 2026-12-09
**Kya:** Pehle Accounts phir Sales / Purchase; voucher Alter + edit log; stock / COGS Tally jaisa; ek shared vanilla JS keyboard file (CLAUDE.md sec 2 ka apwaad); invoice-before-dispatch gate hatega, Tally jaisa flow (T6 me); Quotation / cost-loss lock / Profit page Tally ke bahar rahenge; Tally XML import / export abhi nahi; pehle T0 (asli Tally screenshots + mockup approve) phir code.
**Kyun:** Client ka employee Tally ka aadi hoga, exact Tally anubhav chahiye.
**Dhyan:** Detail `tally_audit_2026_12_09.md` sec 8; T0 checklist `tally_t0_screens_checklist.md`. Abhi ke Ready-challan gate ko T6 tak chhedna nahi.

### Decision: Point 14 - T0 mockups Claude ne research se banaye (user approve nahi karega)
**Date:** 2026-12-09
**Kya:** User ne kabhi Tally nahi dekha aur uske paas copy nahi, to T0 ka tareeka badla: Claude ne TallyHelp ke asli screenshots / help pages dekh ke `mockups/tally/` me static mockups banaye (vanilla JS, `tally.js` shared keyboard engine: F4-F9 vouchers, Alt+G Go To, type-ahead ledger list, Enter / Esc / Ctrl+A). Colours: halka neela title bar, Payment peach / Sales hara background, orange-peela selected row, P&L aur Balance Sheet do-taraf, Trial Balance debit / credit.
**Kyun:** User ne kaha "tu hi bana, khud research karke dekh lena".
**Dhyan:** Ye mockups unverified hain (Gateway ka exact layout yaad se, baaki help-page screenshots se). Code se pehle client ke accountant / asli Tally se milana zaroori. Demo numbers consistent hain (TB, P&L, Balance Sheet balance karte hain; closing stock inventory se).

### Decision: Tally screens me Nrupex colour theme + product picker app jaisa (sequence)
**Date:** 2026-12-09
**Kya:** (1) Tally replica me layout / keyboard flow Tally ka, par COLOURS Nrupex theme ke (`app/static/js/theme.js` tokens: accent #0B5BEF, ink #0B1220, mist #F3F6FB; selected row royal blue + safed text; Nrupex logo top bar me). Tally ke peach / hara / peela colours nahi. (2) Jahan bhi product chunna ho (Sales / Purchase invoice item row), wahi sequence jo app me bana hai: Category chuno, phir us category ke attributes ek-ek karke (Alloy Grade, Thickness, Flux, Spool ...), phir final product; sirf ek bacha ho to khud chun jata hai; chune hue steps breadcrumb me, khaali par Backspace = ek step peeche. Flat "stock item list" nahi.
**Kyun:** User ka kehna (9 Dec) - client ke products attribute-wise bante hain, aur brand colours Nrupex ke hi rahein.
**Dhyan:** Asli build me categories / attributes DB se aayenge (hardcode nahi, CLAUDE.md rule 1); mockup ka data `mockups/tally/tally.js` me `T.categories` / `T.products`.

### Decision: Point 14 / T1 - voucher numbering aur Alter (Tally jaisa)
**Date:** 2026-12-09
**Kya:** Voucher number per type per financial year (Apr-Mar), `voucher_no` = `PV/26-27/0014`, alag columns `fy` + `seq`, unique (type, fy, seq). Alter = entries replace, purani halat `voucher_edit_log.before_json` me; voucher number nahi badalta; date dusre FY me nahi ja sakti. Cancel = purana reverse (alag status nahi). Entries ka "never edit/delete" lock ab sirf `alter_voucher` ke session flag (`ALTER_FLAG`) se khulta hai.
**Kyun:** Tally me accountant voucher Alter karta hai aur Edit Log dekhta hai; CLAUDE.md ka "no hard delete" audit trail se bacha rehta hai (kuch gaayab nahi hota).
**Dhyan:** FY ka mahina `FY_START_MONTH` (app/accounts/fy.py) me ek jagah. Purane voucher_no (SV-2026-0001) badle nahi, sirf fy / seq backfill hue. Auto-posting wale voucher (invoice, receipt...) Alter nahi hote - unka document badlega (T6). `current_balance` abhi bhi party ledger par sync hota hai (T1d me hatega).

### Decision: Point 14 / T1d - Ledger.current_balance hata kar balance sirf vouchers se
**Date:** 2026-12-09
**Kya:** `ledgers.current_balance` column drop. `Ledger.current_balance` ab read-only property (SUM of voucher_entries, Cr plus / Dr minus), isliye aging, statements, customer / vendor pages purane code se chalte rahe. Kisi module ko ab balance "badalna" nahi padta - sirf voucher post / reverse karna hai. Bina-voucher purane document ka cancel `reverse_or_adjust` se Opening-type voucher banata hai.
**Kyun:** Tally me ek hi source (vouchers) hota hai; do jagah balance rakhne se drift ka risk tha.
**Dhyan:** Property har baar query karti hai (N customers ki list = N chhoti queries; abhi data chhota hai, badi list me SUM ek query me join kar sakte hain). Migration ek baar purana farak Opening voucher me daalti hai.

### Decision: Point 14 / T1e - accounts amounts Numeric + paise-exact totals
**Date:** 2026-12-09
**Kya:** `voucher_entries.amount` aur `ledgers.opening_balance` = `Numeric(14,2, asdecimal=False)`. Balance / report totals SQL me `SUM(CAST(ROUND(amount*100) AS BIGINT))` (`entry_cents()` in models.py), kabhi float SUM nahi. Naya total nikalna ho to isi helper se.
**Kyun:** Tally me paise tak exact hisaab chahiye; float SUM me bahut chhota farak aa sakta hai. SQLite me Numeric asal me bhi float jaisa store hota hai, isliye asli guarantee integer-paise sums se aati hai; PostgreSQL migration par Numeric asli Decimal ban jayega.
**Dhyan:** Baaki modules (invoice, receipt, PO...) ke money columns abhi Float. Unhe Sales / Purchase Tally steps (T6) me dekhenge, abhi nahi chhede.

### Decision: Point 14 / T4 - Voucher entry: single + double mode, JSON save, alter sirf manual voucher
**Date:** 2026-12-09
**Kya:** Tally voucher screen me client JS lines banata hai (single entry me Account line apne aap), server sirf lines JSON lekar post_manual / lter_manual / everse_manual chalata hai - purane rules (Payment me Cr cash / bank, Contra sirf cash / bank, Journal me cash nahi) wahi. Cancel = reversal (Tally Cancel jaisa). Auto-posting wale voucher yahan alter nahi.
**Kyun:** Ek hi posting engine rahe, UI alag; accounting rule frontend par nahi backend par enforce.
**Dhyan:** Amount JS me paise integer se jodte hain. Date future nahi, alter me same FY zaroori.

### Decision: Point 14 / T3 - Masters: party ledger yahan nahi, delete nahi, opening = delta voucher
**Date:** 2026-12-09
**Kya:** Tally Create / Alter ledger-group screens ban gaye (pp/tally/masters.py, logic pp/accounts/masters.py). Customer / Vendor ledger yahan sirf Display; wo Customers / Vendors master se hi banta / badalta hai (T6 me Sales / Purchase ke saath ek karenge). Ledger ka Tally-Delete = Deactivate (is_active False, balance zero ho tab); group ko delete nahi karte. Opening balance badalna = sirf farak ka naya Opening voucher.
**Kyun:** CLAUDE.md ka no-hard-delete niyam; purane voucher kabhi nahi badalte (audit trail); party ledger do jagah se badalne par Customer / Vendor master aur ledger ka naam / GSTIN alag ho jate.
**Dhyan:** Group Alter par nature badli to uske sub-groups ki bhi badalti hai aur reports naye grouping se chalti hain (Tally jaisa). Naya default group chahiye to migration me jodo (c3f6b9d2e5a8 jaisa).

### Decision: Point 14 / T2 - Tally shell alag base template, purane ERP se alag permission key
**Date:** 2026-12-09
**Kya:** /tally (blueprint 	ally) ka apna 	ally_base.html (sidebar nahi, Tally jaisa window + F-key panel) aur shared 	ally.js / 	ally.css. Permission key 	ally (Tally view); andar ke screens apni existing permission se chalte hain. Gateway menu pp/tally/routes.py ke MENU list me - naya screen jodna ho to wahin ek row.
**Kyun:** Client ko Tally jaisa UI / keyboard flow chahiye jo ERP sidebar layout me fit nahi baithta; purana ERP touch nahi hota, dono saath chal sakte hain.

### Decision: Dispatch sirf invoice ke baad (Ready challan -> Dispatch)
**Date:** 2026-12-09
**Kya:** Challan pehle `Ready` banta hai (documents, packing list, bilty chalte hain; FG maal hold hota hai par stock movement nahi; box stock nahi ghatta). Invoice sirf Invoices page se banta hai (Documents page ka Create invoice wahin redirect karta hai). Invoice `Posted` ho tab hi "Dispatch" button: FG DISPATCH rows + box stock + status `Dispatched` (`dispatch_challan` in dispatch/stock.py). Loss wala invoice (Waiting approval) Owner approve kare tab tak dispatch band. Ready challan cancel = hold chhoot jata hai.
**Kyun:** User: jaise vendor ka invoice maal ke saath aata hai, waise hi hamara invoice pehle bane, phir maal jaye; ek-click ka chhupa invoice galat tha.
**Dhyan:** Sales return sirf Dispatched challan par. Profit / billing Ready + Dispatched dono challan ginte hain. Purane challan (migration se pehle) Dispatched hi rehte hain.

### Decision: Point 4 — Packaging Production se hata kar Dispatch par
**Date:** 2026-12-09
**Kya:** "Packing" work stage master me inactive (migration `d6f1a3b8c2e4`, naam se match). Production order me us stage ka packing material (box) nahi aata; spool jaise chalu stage ke material aate hain. Dispatch par ek global "Standard box" setting (packing material + KG, abhi 20 KG corrugated). Challan par "Boxes used" **haath se** likhte hain (auto KG/20 nahi — user ka faisla); isse box ka stock FIFO lot se ghatta hai, challan cancel par wapas. Dispatched list me Packing List print (rate ke bina).
**Kyun:** 115 PCS jaise loose maal ko production me box ka adhura hissa na banana pade; packing tab ho jab asli dispatch quantity pata ho.
**Dhyan:** Packing List me box-wise breakup nahi (sirf total boxes). Product master me kisi product ko bina stage ka box line di to wo production order me aayegi — jaan boojh kar roka nahi.

### Decision: Point 9 — quotation product picker + Below-Cost Lock (Owner approval)
**Date:** 2026-12-08
**Kya:** (A) Quotation line me product Category → Alloy → Thickness → Flux → Spool cascade se chunte hain (Production order jaisa), customer ko sirf naam, internal code nahi. (B) Rate (discount ke baad) aaj ki poori cost (`last_costs`) se kam ho to quotation save hoti hai par status "Waiting approval" (UI: "Waiting for Owner"); Send/Print/Approve/Finalize band. Approver = special permission `quotations.approve_loss` (Admin/Developer), note (min 3 chars) ke saath. Salesperson ko cost figure nahi, sirf `+/− ₹X` farak (`/quotations/margin`). Rate badhane par Draft wapas; Sent ko revise karke below cost karo to phir Waiting; approval ke baad rate phir below cost edit ho to approval dobara.
**Kyun:** Loss me quote jaana Owner ki jaankari ke bina na ho, par salesperson ka kaam na ruke (save ho) aur cost secret rahe.
**Pending (user ne baad me bola):** Point 8 Live Quotation Cost Calculator (sales/account wala), 11, 13b. Invoice-level loss lock pehle se tha (`sales_invoices/billing.py`).

### Decision: Client meeting 3 ke changes — user Flask + Jinja khud type kare, AI frontend sambhale
**Date:** 2026-12-02
**Kya:** Meeting 3 (1 Dec) ke 14 points `changes.md` me (detail) aur checklist artifact me (titles). Chhote changes pehle, Tally-style Accounting baad me alag plan se. Kaam ka batwara: user = Flask + Jinja, AI = frontend (Tailwind/CSS/JS) + sikhana. Point 5a (scrap unit) ka design: har stage ka scrap KG me store hota hai; Record Output me stage-wise list (stage, KG, PCS equivalent, type) + Good/Rework/Scrap/Loss ke saath unit. Lesson 1 = Jinja unit label, Lesson 2 = Flask `scrap_stages`.
**Kyun:** User AI ke bina bhi code samajh kar maintain karna chahta hai (copy nahi, khud likhna).
**Trap (4 Dec, beta):** Dashboard ka beta deploy `flask db upgrade` apne aap nahi chalata — beta DB 5 Nov se atka tha, login 500. Naya model/migration aaye to beta par upgrade alag se chalana. Autogenerate wali "constraint rename" lines fresh DB par fail hoti hain — migration me pehle naam check karo.
**Dhyan:** Scrap yard ka stock abhi product unit (PCS) me judta dikhta hai (`production_output/posting.py`), jabki scrap KG me bikta hoga — alag sawal, 5a me nahi chheda.

### Decision: Allowance % + RM used ek hi entry + leftover output se pehle wapas
**Date:** 2026-11-02
**Kya:** Har RM ka apna allowance % (order form me per-material Spare %; pehle order par ek tha, 2026-11-03 badla). Material issue me needed aur spare alag. Stage complete par us stage ke issued RM ki asli use ek hi baar (rounds nahi) + optional working hours. Bacha hua (issued - used) Output se pehle Material return se store me jaana zaroori. Output sirf used maal consume karta hai.
**Kyun:** Flux jaisa maal kharab ho to extra round / extra issue / naya PO ka jhanjhat nahi; cost aur variance asli use se; unused spare WIP me phansa na rahe.
**Dhyan:** Jis line ki use likhi nahi, wahan purana tareeka (output par saara WIP use). Material plan me demand = needed + spare jab tak stage ki use na likhi ho.

### Decision: Flask feature ke saath related HTML/Jinja bhi sikhao — chupke template mat badlo
**Date:** 2026-09-19
**Kya:** Part 2 me jab koi feature develop/seekhai ho (search, filter, form, toggle), AI sirf Python mat sikhayega / HTML khud silent edit nahi karega. Har aise step me CONCEPT + TYPE THIS me **Flask aur related HTML dono** — taaki user ko pata ho “backend change → template me yahan `name` / form / button / value”.
**Kyun:** User ne explicitly bola: AI HTML khud change kar deta hai aur batata nahi; kal ko khud maintain karne ke liye pair samajhna zaroori hai. Search step pe ye gap clear hua.
**How to apply:** Har micro-step jahan template touch ho: (1) CONCEPT me dono sides, (2) WHERE me dono paths, (3) TYPE THIS me chhota Python + chhota Jinja, (4) user type kare. Exception: user bole “tum likh do” / pure visual polish / Part 1 mockup-only.

### Decision: List Search/Filter pehle Flask (server) seekho; JS sirf chhote UI helpers
**Date:** 2026-09-19
**Kya:** Unit Master jaisi list pe Search / status filter pehle `request.args` + SQLAlchemy query se banengen. Client-side JS search optional polish baad me. Modal open/close jaisa chhota JS OK.
**Kyun:** User ko JS nahi aati; goal Flask se khud maintain karna hai. Server-side search ERP me badi data ke liye sahi bhi hai (pagination, security, bookmarkable URL).
**How to apply:** Naya list feature pehle route + form GET sikhao; “sirf JS se filter” tab jab user deliberately UI polish maange.

**Date:** 2026-09-17
**Kya:** Flask backend (Part 2) AI dump nahi karega. Har micro-step: CONCEPT → WHERE → TYPE THIS (chhota) → RUN → CHECK. User khud type karega. Poora playbook `learning.md`; Cursor rule `.cursor/rules/manual-learning.mdc`; `CLAUDE.md` §0A.
**Kyun:** User ka pehle se goal — AI/dost ke bina bhi maintain/debug. Claude session limit pe plan adhoora reh gaya tha; isliye rule files me permanently lock kiya taaki koi bhi agent continue kar sake.
**How to apply:** Part 2 start pe pehle `learning.md` + tracker Current Focus. Ek message = ek micro-step. Poori module files mat generate karo jab tak user explicitly na bole. Tracker me hamesha next micro-step ID likho (e.g. `Part2 / Unit / F5`).

### Decision: Naya phase shuru hote hi, sidebar section turant PEHLE hi file me add karo — baad ke liye mat chhodo
**Date:** 2026-09-17
**Kya:** Jab bhi koi naya phase/module-group (jaise Phase 3 Inventory, Phase 4 Manufacturing) shuru hota hai, uska sidebar nav-section (`<div>` heading + links) us phase ki **pehli hi file** me daal do — aur wahi block copy-paste karke us phase ki baaki saari files me bhi turant daalo, ek saath. "Baad me add karenge" mat socho.
**Kyun:** Phase 3/4 ki 8 Cursor-built files verify karte waqt do inconsistency bugs mile: (1) Phase 4 ki saari 4 files me "Procurement" sidebar section poora gayab tha (jabki Phase 3 files me tha) — matlab Manufacturing screen se seedha Procurement tak jaane ka koi rasta nahi tha. (2) Phase 3 ki 3 files me "Manufacturing" section bilkul nahi tha, 1 file me sirf aadha (1 link out of 4) tha — clearly alag-alag time pe alag-alag reference file dekh ke banayi gayi thi.
**Result:** Sabhi 8 files ka sidebar ab identical/consistent hai — Masters → Procurement → Inventory → Manufacturing, har section har file me poora.
**How to apply:** Future phases (Sales/E-Way Bill, Accounting, etc.) shuru karte waqt: (a) us phase ki pehli file banate hi uska sidebar-section-block save kar lo (reusable canonical version), (b) us block ko us phase ki HAR file me insert karo — pehli file banate waqt hi, last file tak wait mat karo, (c) verification pass me sabse pehle yeh check karo ki sab phases ke sidebar blocks har file me identical hain (ek file khol ke baaki se diff karna sabse tez tareeka hai).

---

### Decision: UI text hamesha English, sirf code comments Hinglish
**Date:** 2026-09-16
**Kya:** App ke andar jo bhi text end-user ko dikhta hai (buttons, tooltips, empty-state messages, alert() popups, help text) — hamesha **English** me hoga. Hinglish sirf code comments tak limited hai (`<!-- -->`, `//`, `/* */`, Python `#`).
**Kyun:** Vendor Master ke View panel me maine galti se Payment Terms/Opening Balance ke explanation notes Hinglish me likh diye the seedha UI ke andar (jaise "30 din ka credit period"). User ne turant point out kiya "web me aisa Hinglish text nahi chahiye" — matlab yeh ek real product hai, professional English UI honi chahiye; Hinglish sirf development-time ka tool hai (mujhe/user ko code samajhne ke liye), end-user-facing nahi.
**Result:** Unit, Machine, Vendor teeno mockups me poora sweep kiya — saare visible strings English me convert kiye (comments waise hi Hinglish rahe).
**How to apply:** Naya module banate waqt shuru se hi yeh yaad rakho — jo bhi `<span>`, `<p>`, button text, `title=""`, `placeholder=""`, `alert()`, JS string jo screen pe dikhega — English likho. Sirf `<!--` comment ya `//`/`/* */` ke andar Hinglish likhna hai.

---

### Decision: Transaction documents me status-advance buttons live hone chahiye, sirf decorative nahi
**Date:** 2026-09-16
**Kya:** Jab kisi document ka koi "next step" button ho (PO ka "Confirm", GRN ka "Post GRN", Invoice/Return ka "Post"), usse sirf button ki tarah dikhana kaafi nahi — click karne par row ka status/badge/related fields turant (client-side, mock) update hone chahiye, jaisa Phase 1 ke toggle-switch me hota tha. Isi tarah jo "byproduct" documents automatically generate hote hain (jaise QC reject hone par "Rejection Memo") unka bhi apna **View panel** hona chahiye, sirf naam mention karna kaafi nahi.
**Kyun:** User ne dekha ki Cursor-built Phase 2 mockups me "Memo" button aur "Confirm"/"Post GRN"/"Post" buttons sirf dikhave ke the — click karne par kuch hota hi nahi tha. Isse flow "samajhne" ka poora maksad adhoora reh jaata — user poochh baitha "memo kahan se dekhein, status kaise badlenge."
**Result:** `inward_qc.html` me Memo view panel banaya; `purchase_order.html`/`gate_inward_grn.html`/`purchase_invoice.html`/`purchase_return.html` me status-advance buttons ko live kiya (row update + filter count update + mock alert).
**How to apply:** Future transaction-flow modules (Phase 3 onwards) me shuru se hi yeh pattern follow karo — koi bhi "Draft→next status" button banao to usse turant hi wire kar do, baad me alag se fix karne ka wait mat karo. Byproduct/auto-generated documents (memos, vouchers, etc.) ka bhi apna mini View panel banao unke pehli baar mention hote hi.

---

### Decision: "View" button pattern — jab table me kuch fields hide hon, unhe read-only panel me dikhao
**Date:** 2026-09-16
**Kya:** Jab kisi module ki table me saari fields nahi dikhti (jaise Vendor Master — 15 fields hain, table me sirf 9), tab Actions column me "Edit" ke saath ek **"View" button** bhi hona chahiye jo saari fields (jo table me nahi hain wo bhi) ek **read-only** slide-over panel me dikhaye — Edit se alag color (neutral, copper nahi) taaki galti se edit-mode na khule.
**Kyun:** User ne Vendor Master ki table dekh ke kaha "Payment Terms/Opening Balance samajh nahi aaya, mujhe sari fields samjhao aur data dekhne ke liye View button chahiye" — matlab sirf explain karna kaafi nahi tha, UI me hi ek permanent "dekhne ka tareeka" chahiye tha jo baar-baar poochne ki zaroorat na banaye.
**Result:** Vendor Master me View button + panel add kiya, saath hi confusing fields (Payment Terms, Opening Balance) ke column headers pe hover-tooltip bhi add kiya, aur View panel ke andar in fields ke aage chhota plain-language explanation bhi ("Net 30 = 30 din ka credit period", "₹15,000 Cr = hum vendor ko dena baaki hain").
**How to apply:** Customer Master (jo Vendor jaisa hi 11+ field wala module hai) me bhi yehi View pattern chahiye. Unit/Machine Master ko View button ki zaroorat nahi thi kyunki unki saari fields already table me dikh rahi thi — sirf tab View add karo jab table curated/incomplete ho.

---

### Decision: Field-completeness decisions Claude khud le, user sirf visual/UX review kare
**Date:** 2026-09-16
**Kya:** Jab bhi kisi module ke fields decide karne hon (kaunse fields honge, kya zaroori hai), Claude requirements doc (`Manufacturing_ERP_Unified_Requirements_Specification.md` Section 4) se seedha nikal ke decide karega — user se field-by-field confirmation nahi maangega. User ka review sirf **visual/UX** cheezon tak limited hai (layout, colors, spacing, kya use karne mein aasan hai) — fields ka business-correctness woh judge nahi kar sakta.
**Kyun:** User ne khud kaha "mujhe nahi pata inme kya fields aayenge, tu soch ke batana" — unke paas ERP/accounting domain knowledge nahi hai (ki Vendor Master me GSTIN/PAN/Payment Terms kyun zaroori hain), isliye unse field-list approve karwana unfair hai — wo meaningfully evaluate nahi kar sakte.
**How to apply:** Naya module banate waqt fields seedha requirements doc se lo (jo already research kiya hua hai), zaroorat ho to reasonable business judgment se thoda extend karo (jaise Bank Details ko Bank Name/IFSC/Account Number me todna), aur user ko sirf yeh poocho "yeh page dikhta/use hota kaisa hai" — "yeh fields sahi hain kya" mat poocho.

---

### Decision: Workflow revise — "sab mockups pehle, phir sab backend" (Part 1 / Part 2 split)
**Date:** 2026-09-16
**Kya:** Purana plan tha: har module (Unit, Machine, Vendor, Customer, Raw Material, Product) ka poora A→B→C→D loop ek-ek karke poora karo, tabhi agle module pe jao. **Yeh badal diya gaya hai.** Naya plan: pehle sab 6 modules ke sirf Step A (mock frontend) banao aur approve karo (**Part 1**), sab mockups dekhne ke baad hi kisi bhi module ka backend (Step B/C/D) shuru hoga (**Part 2**).
**Kyun:** User ne explicitly kaha "taaki hum jaan sakein ki kaise sab kahan join hota hai" — matlab poori ERP ka visual/structural picture pehle dekhna chahte hain (sab sidebar links, sab pages ka look) taaki system ka overall shape samajh aaye, uske baad hi technical/backend complexity me jaayein.
**Important context:** Yeh decision **kal ke decision (2026-09-15) se ulta hai** — kal explicitly poocha gaya tha (2 options: "continue per-module" vs "sab mockup pehle") aur user ne "continue per-module" chuna tha. Aaj mann badal gaya. Isliye Unit Master ka backend (jo pehle se ban chuka tha aur tested tha — Flask app, SQLite database, Add/Toggle routes) **jaan-boojhkar delete kar diya gaya** taaki sab 6 modules exactly same stage (sirf mockup) pe ho, koi ek module aage na ho.
**Result:** `development.md` Section 0 revise kiya (Part 1/Part 2 structure), `tracker.md` ka Phase 1 tracker bhi isi structure me restructure kiya. `app/`, `run.py`, `requirements.txt`, `instance/erp.db` delete kiye — dobara Part 2 me banenge (isi baar bhi bilkul same tareeke se, kyunki wo approach kaam kar rahi thi, sirf timing badli hai).
**How to apply:** Agar user phir se mann badle, is baar bhi CLAUDE.md ke rule ke hisaab se — pehle purane decision se conflict point out karo, confirm karo, phir badlo. Backend dobara banate waqt Unit Master ke liye maine jo code likha tha wahi pattern use karna (models.py/extensions.py/routes.py structure) — dobara design karne ki zaroorat nahi, bas dobara likhna hai.

---

### Decision: Jinja templates me hamesha `{# #}` comment use karo, `<!-- -->` nahi
**Date:** 2026-09-15
**Kya:** Flask/Jinja `.html` template files (base.html, units.html, aage sab modules) me comments likhte waqt hamesha Jinja ka apna `{# ... #}` style use karna — normal HTML `<!-- ... -->` comment nahi. Aur `{# #}` comment ke ANDAR bhi kabhi ek aur nested `{# #}` ya literal curly-percent/curly-curly example likhne ki koshish mat karna — jaise hi ek premature closing sequence milti hai, comment wahin khatam ho jaata hai aur baaki text real template code ki tarah parse hone lagta hai (syntax error deta hai).
**Kyun:** Step B (Unit Master Flask conversion) banate waqt yeh exact galti hui — `base.html` ke top comment me HTML-style comment ke andar Jinja tag syntax example likha tha, jo khud Jinja engine ne parse karne ki koshish ki aur `TemplateSyntaxError` diya. Server test karte waqt (curl se `/units` hit kiya) yeh pakड़ा gaya.
**How to apply:** Naya template file banate waqt (Machine, Vendor, Customer, etc.) top-level ya inline comments ke liye `{# ... #}` use karo, aur comment ke andar Jinja syntax "example" dena ho to literal `{%`/`%}`/`{{`/`}}`/`{#`/`#}` characters likhne se bacho — words me describe karo (jaise "curly-percent tag" ki jagah seedha likh dena).

---

### Decision: Table columns — fixed px width for content, ek column flexible (px-based colgroup technique)
**Date:** 2026-09-15
**Kya:** Data tables me `%`-based colgroup widths use nahi karni — bade/wide screen par short-text columns (jaise "Full name": "Kilogram", "Gram") % width ke hisaab se zabardasti stretch ho jaate hain aur beech me bada khaali gap dikhta hai. Sahi tarika: `table-layout: fixed` rakho, per-column **fixed px width** do (content ke hisaab se, jaise # =44px, Code=92px), aur flexible column (usually "Actions", jahan trailing space normal dikhta hai) ko **explicit `width: calc(100% - <baaki columns ka total px>)`** do.
**Correction 1 (same day):** Pehle socha tha ki flexible column ka `<col>` bas width-less chhod dene se (koi width attribute hi nahi) wo khud bachi hui jagah le lega — practically yeh reliably kaam nahi kiya (Actions column chhota reh gaya, page ka right side pura blank dikha). `calc(100% - Npx)` explicit value dene se yeh guaranteed kaam karta hai.
**Correction 2 / Final decision (same day):** `calc()` se Actions column ko poora leftover space diya to Actions hi bahut chauda (30%+) ho gaya aur wahi "ek jagah bada khaali block" problem repeat ho gayi, bas column badal gaya. User ko 2 options diye (AskUserQuestion se): (a) table ko compact/content-width rakho, ya (b) poori width cover karo lekin gap har column me evenly spread karo. **User ne (b) chuna.** Final approach: colgroup % based hai (#5%, Code9%, Full name22%, Base unit14%, Status20%, Actions30%), aur **saare columns (headers + data cells) center-aligned** hain (`text-align:center` — sirf # column left rehta hai) + Actions ke andar Edit/Toggle bhi `justify-center` se center kiye. Isse extra space kisi ek jagah "khaali block" nahi lagta, balki har cell me evenly padding jaisa spread hota hai.
**How to apply (updated):** Future modules me bhi is "poori width + center-align sab kuch" pattern ko default maano jab tak user kuch aur na kahe — sirf ek column ko flex/calc dena (jaisa pehle try kiya) is user ke liye kaam nahi karta.
**Kyun:** Pehle attempt me maine page/`<main>` ka hi max-width chhota kar diya tha (1680→1120px) taaki columns ke gaps chhote dikhein — lekin isse page ke SIDE me khaali jagah dikhne lagi, jo user ko bilkul pasand nahi aaya ("pehle sahi tha"). Asli problem page-level nahi, table-level tha — column sizing ka tareeka galat tha.
**Result:** `<main>` ka max-width cap poora hata diya (page phir se full-width hai). Table ke colgroup ko %  se px me convert kiya, sirf Actions column flexible chhoda. `mockups/unit_master.html`.
**How to apply:** Future modules (Machine, Vendor, Customer, Raw Material, Product tables) me bhi yehi pattern follow karo — pehle content dekh ke har column ka natural px width tay karo, phir sirf ek "safe" trailing column (aksar Actions) ko flexible rakho. Kabhi bhi poori page ko chhota mat karo sirf table ke andar ke gaps fix karne ke liye — yeh do alag problems hain.

---

### Decision: Status badges (green/red) brand-theme-lock se alag hain
**Date:** 2026-09-15
**Kya:** Sidebar/buttons/header/links etc. (brand chrome) sirf Ink/Copper/Teal/Mist use karenge — lekin Active/Stopped jaise status badges ke liye `success` (green) aur `stop` (red) naam se do alag tokens `tailwind.config` me defined hain. Yeh brand-lock rule violate nahi karte.
**Kyun:** Requirements doc (Section 6.3) khud semantic status colors (green=success/active, red=error/stopped) mandate karta hai — ERP me status turant pehchanna zaroori hai, sirf copper/teal se "active vs stopped" clearly distinguish nahi hota. User ne "header me green sahi nahi laga" complain kiya tha — asli issue yeh tha ki "Quick help" link ka stray teal color toolbar me akela odd lag raha tha, aur status badges inline `style="..."` (CSS variables) se ban rahe the jo Tailwind class system se inconsistent tha — status concept khud galat nahi tha.
**Result:** `success`/`stop` tokens add kiye, saare status badges/buttons ab consistent Tailwind classes use karte hain (koi inline style nahi). "Quick help" link color copper-text kar diya. Saath hi Cursor ne "Category" aur "Used in" naam ke 2 faltu columns add kar diye the (requirements doc ke Unit table schema me hain hi nahi) — hata diye.
**How to apply:** Future modules me bhi status/success/error indicate karne ke liye green/amber/red use karna theme-lock rule todna nahi maana jayega — lekin brand chrome (nav, buttons, headers) hamesha Ink/Copper/Teal/Mist hi rahega.

---

### Decision: Brand color plate + logo (Wire Soldering ERP)
**Date:** 2026-09-15
**Kya:** Default sky-blue/slate theme hata ke business-fit palette:
- **Ink** `#0F2F32` — sidebar / dark surfaces
- **Copper** `#C46B2D` — primary buttons, active nav, accents (copper wire feel)
- **Teal** `#2A6B6E` — info/tips
- **Mist** `#F3F5F4` — page background
Logo file: `mockups/assets/wire_soldering_logo.png` (coil/W mark, ink + copper).
**Kyun:** User ko generic blue theme pasand nahi aaya; wire soldering business ke liye copper + factory ink zyada relevant aur recognizable hai.
**Update (same day):** Dark sidebar pe logo white-box / chhota dikh raha tha — sidebar **light white** kar diya, logo 48px + `object-contain`, design swatches user UI se hata diye. Active menu = soft copper bg + border.
**Rule:** UI me **gradient colors mat use karo** — sirf solid brand colors (Ink / Copper / Teal / Mist).
**Rule (user feedback):** Color theme bar-bar mat badlo. Light sidebar + copper accents **locked**. UI/UX improve karte waqt sirf spacing/layout/density/clarity touch karo — theme mat flip karo.
**How to apply:** Future mockups/Flask templates isi CSS variables / Tailwind `ink`/`copper`/`brand` colors follow karein — naya random blue/purple/dark theme mat lao. Gradients bhi mat lao.

### Decision: Do purani requirement docs ko ek unified doc me merge kiya
**Date:** 2026-09-15
**Kya:** `Dynamic_Manufacturing_ERP_Master_Requirements_Specification.md` (English, compliance-heavy) aur `manufacturing_erp_module_wise_phase_flow_requirements-1.md` (Hinglish, functional flow) — dono ko merge karke `Manufacturing_ERP_Unified_Requirements_Specification.md` banaya.
**Kyun:** Dono docs same "Phase N" number pe alag-alag content rakhte the (jaise Phase 6 ek doc me Sales/E-Invoicing tha, doosre me Lab/QC) — isse confusion hoti. Doosri doc me E-Invoicing/E-Way Bill ko "future/optional" bataya gaya tha jabki ₹15Cr+ turnover pe yeh legally mandatory hai.
**Result:** Ab sirf ek hi Phase roadmap (0–13) use hoga — purani do files sirf reference/backup ke liye Downloads folder me move kar di gayi hain, unko future development ke liye use nahi karna.

---

### Decision: Tech Stack — Flask + Jinja2 + Tailwind CSS (CDN) + SQLite + SQLAlchemy
**Date:** 2026-09-15
**Kya:** Poore project ke liye React/Laravel/separate JS framework use nahi karenge. Sab kuch Flask (Python) centric rahega.
**Kyun:**
- User (business owner) ne khud bataya: unko Flask thoda-bahut aata hai, React/Laravel/HTML-CSS-JS nahi aata.
- Main concern yeh thi: agar future me koi AI coding agent available na ho, toh user khud errors solve kar sake — isliye single-language (Python), well-documented, huge-community stack chuna.
- Laravel option tha (dost jaanta hai) lekin reject kiya kyunki isse user apne dost pe hi permanently dependent ho jaata — jo exactly wo problem hai jisse bachna hai.
- Database: PostgreSQL ki jagah **SQLite** se shuru kiya — kyunki SQLite ek single file hai, koi separate database server manage nahi karna padta (ek kam moving part = kam cheezein jo galat ho sakti hain). Business jab multi-user scale pe jayegi, tab SQLAlchemy ke through PostgreSQL pe migrate kar sakte hain.
- Tailwind CSS rakha (sirf CSS classes, koi build step/install nahi — CDN link se) lekin shadcn/ui (jo React-only hai) drop kiya.
**Result:** `development.md` isi stack ke around likha gaya hai. Koi bhi future kaam isse deviate na kare bina explicit discussion ke — yeh rule `CLAUDE.md` me bhi likha hai.

---

### Decision: Development Workflow — Mock Frontend First, Har Module Alag-Alag
**Date:** 2026-09-15
**Kya:** Har module (Unit, Machine, Vendor, Customer, Raw Material, Product) 4 steps se guzarta hai: A) static HTML mockup (fake data) → B) Flask/Jinja2 me convert → C) database + backend → D) real data se connect. Ek time pe ek hi module, sab saath me nahi.
**Kyun:** User ne explicitly kaha ki pehle mock frontend dekh ke approve karna chahte hain, tabhi aage badhna hai — taaki backend rebuild na karna pade agar UI me kuch missing nikle. Chhote steps isliye taaki user seekh bhi sake aur har cheez samajh ke aage badhe.
**Result:** Poora plan `development.md` me hai. `tracker.md` me har module ke 4 steps checkbox se track hote hain.

---

### Decision: Mock Frontend (Step A) ab Claude khud banata hai (Cursor nahi)
**Date:** 2026-09-15 (original), **Revised 2026-09-16**
**Kya (original):** Step A ke static HTML mockups user khud **Cursor** (AI code editor) se banwayenge, Claude sirf review/check karega.
**Kya (revised 2026-09-16):** User ne kaha "hum Cursor se nahi banva rahe, tum khud banao" — ab Claude directly mockup HTML files banata hai, Unit Master (`mockups/unit_master.html`) ke approved theme/design/UI-UX ko exactly follow karte hue (Ink/Copper/Teal/Mist colors, IBM Plex Sans font, full-width center-aligned tables, sidebar pattern, toggle-switch ya status-badge pattern).
**Kyun:** Cursor se banwane me kaafi rounds lage the (green header, faltu columns, font size, spacing issues) jo baar-baar Claude ko hi fix karne pade — user ne decide kiya seedha Claude khud banaye, established design system follow karte hue, taaki pehli baar me hi sahi aaye.
**How to apply:** Naya module mockup banate waqt hamesha `mockups/unit_master.html` ko reference/base banao — wahi color tokens, font, table column-sizing technique (fixed % + center-align, jaisa memory.md ke "Table columns" decision me hai), sidebar structure copy karo, sirf us module ke apne fields/data badlo.

---

### Decision: Code Comments Hinglish me, Beginner-Friendly
**Date:** 2026-09-15
**Kya:** Har Python/HTML file me comments Hinglish (mix Hindi-English, Roman script) me likhe jayenge, jo batayein "yeh kya kar raha hai" aur "kyun zaroori hai" — taaki user khud manually code padh ke samajh sake aur edit kar sake.
**Kyun:** User professional developer nahi hai, seekhte hue project banwa raha hai, aur future me AI agent ke bina bhi khud maintain karna chahta hai.
**How to apply:** Sirf English technical comments kaafi nahi — jahan bhi non-obvious logic ho (jaise "kyun soft-delete kar rahe hain, hard-delete nahi"), Hinglish me ek line explain karo.

### Decision: Dropdown ke options ko alag master + nullable FK banao, text column nahi (2026-10-02)
**Date:** 2026-10-02
**Kya:** Vendor form ka "Vendor type" dropdown pehle ek hardcoded 5-options list + `Vendor.vendor_type` text column tha. Ab alag simple master `VendorType` (`vendor_types` table — Charges/State jaisa: auto code `VT-0001`, Active/Stopped, soft-delete) bana diya, aur Vendor me `vendor_type_id` FK (**OPTIONAL / nullable**) + `vendor_type` relationship.
**Kyun:** User ne bola "vendor me jo vendor type dropdown he uska bhi master banana he" — dropdown values user-managed master se aani chahiye, na ki code me hardcode. Nullable isliye ki type optional field hai (blank = koi type nahi), aur purane vendors ka data migration me safe rahe.
**How to apply:** Jab bhi koi form field ek fixed "options ki list" ho aur user unhe khud add/edit karna chahe → uske liye alag simple master banao; field ko us master ka FK (agar field optional ho to nullable) banao; text column bilkul na rakho. Migration pattern: FK nullable add → purane text ko `master.name` se match karke backfill → purana text drop.

### Decision: Payment Terms Master + teeno consumers (Vendor/Customer/PO) nullable FK (2026-10-02)
**Date:** 2026-10-02
**Kya:** "Payment terms" dropdown pehle teeno forms (Vendor, Customer, PurchaseOrder) me hardcoded 5 options tha (Advance / Net 15 / Net 30 / Net 45 / Net 60) aur har table me ek free-text `payment_terms` column. Ab alag simple master `PaymentTerm` (`payment_terms` table — Charges/State/VendorType jaisa: auto code `PT-0001`, Active/Stopped, soft-delete) bana diya, aur teeno me `payment_terms_id` FK (**OPTIONAL / nullable**) + `payment_terms` relationship. Wahi 5 purane options master me seed kiye (`PT-0001`..`PT-0005`) taaki name-match backfill clean ho.
**Kyun:** User ne bola "payment terms ka bhi master banade", phir "teeno (Vendor + Customer + PO) connect karo". User ne explicitly **form default blank** ("Select terms…") chaha — pehle Vendor form me "Net 30" apne aap select ho jaata tha, wo auto-default hata diya. Nullable isliye ki terms optional field hai.
**How to apply:** Same "Dropdown → master + nullable FK" rule (upar wala decision) — ek hi baar me teeno consumers connect kiye, ek hi migration me (add → `payment_terms.name` se backfill → purana text drop). **Auto-fill ko id par shift karo:** PO form pe vendor select karne par terms auto-fill pehle name/text se hota tha; ab vendor option pe `data-terms="{{ v.payment_terms_id or '' }}"` aur JS seedha `#po-terms` select ki `value` (id) set karta hai — isliye dropdown option values aur auto-fill dono consistent (id) rehte hain.

### Decision: Production Order plan — product routing + machine capacity + planner (2026-10-19)
**Date:** 2026-10-19
**Kya:** Production Order me plan hota hai: stages (product ke default routing se), har stage ki machines, start date -> ghante / kaam ke din / finish date / roz ka max. Machine ki capacity numeric (KG/hr, hours/day=8). Product par default routing (`ProductRoutingStage`). Order par snapshot (`ProductionOrderStage`, `ProductionOrderStageMachine`). Soldering wire ke **asli stages** master me: Flux Preparation, Melting & Alloying, Ingot Casting, Extrusion, Wire Drawing, Spooling, Testing & QC, Packing (purane galat stages / machines soft-delete).
**Kyun:** User ko order banate waqt hi clarity chahiye (kitna time, kaun si machine, roz kitna). Stages sequential maane (time = jod); working week Mon–Sat (`WEEKLY_OFF` ek jagah, baad me calendar setting). Capacity numbers estimates hain — plant se confirm.
**How to apply:** Plan ka formula sirf `app/production_orders/planning.py` me; form ka JS `planFor` uska mirror hai (dono badlo to parity test chalao). Machine / routing master badalne se purane orders na badlen (snapshot). Actual vs plan baad me Routing tracker se; machine-clash check baaki.

### Decision: Production Order — machine clash, cancel, reschedule rules (2026-10-19)
**Date:** 2026-10-19
**Kya:** Clash = ek machine do active (Draft / Released) orders ke stage-windows me overlap (day-level). Server block karta hai jab tak "Save anyway". Cancel sirf Draft / Released par, reason mandatory, material issue (Draft / Posted) ho to block; order delete nahi hota (status Cancelled). Reschedule sirf start date + machines (qty / recipe nahi).
**Kyun:** User ko order me hi clarity chahiye; machine double-booking chupke na ho. Cancel par WIP me issue hua maal bhoolna nahi chahiye (CLAUDE.md §5: no hard delete).
**How to apply:** Naya status (jaise Completed) aaye to `ACTIVE_STATUSES` (routes.py) me tay karo ki booking ginni hai ya nahi. Clash logic `_clashes` + JS `makePlanWidget.clashesFor` dono badlo (aur `order_rest_test.py` chalao).

### Decision: Production queue — scheduler, RM check, Start (2026-10-19)
**Date:** 2026-10-19
**Kya:** Open orders ek queue (priority = queue_position). Dates scheduler se: stage sequential, machines ek baar me ek order ko, Mon–Sat. RM check queue order me soft reservation (stock -> Open/Partial PO -> buy). "Start production" order ko In production karta hai aur uski dates freeze. Manual start date ki jagah "Earliest start"; machine-clash/"Save anyway" hata diya.
**Kyun:** User ne kaha order queue me hon, priority se chalen, har order par dikhe RM stock hai ya kharidna hai, aur estimated days list me dikhe. Recommended design user ne approve kiya (auto-dates, RM short par date PO tak khisake).
**How to apply:** Naya status (jaise Completed) aaye to `OPEN_STATUSES` (scheduler.py) aur `ACTIVE_STATUSES` (routes.py) dono sochna. Scheduler / `materials.py` ka koi hisaab badlo to `queue_test.py` chalao. Material check abhi lock nahi karta (hard reservation baad me, agar zaroorat padi).

### Decision: Material return + net issued + start needs posted issue (2026-10-19)
**Date:** 2026-10-19
**Kya:** Material return ek alag document (MR-YYYY-NNN, lot-line se). Order ki `issued_qty` = issue - return. Order cancel tab nahi jab WIP me maal; Start ke liye Posted issue zaroori (Draft nahi).
**Kyun:** Production me bacha / galat maal store me wapas aana chahiye (traceability aur sahi stock); Draft issue stock nahi hilata isliye start ke liye kaafi nahi.
**How to apply:** Naye stock movement types `MRET_OUT` / `MRET_IN`, ref type `MRETURN`. Production output module aaye to WIP consumption par return / issue-cancel guards dobara dekhne honge. `posting.py` me `return_to_stock` / `return_cancelled` purchase return ke hain — material return ke naam `material_return_post` / `material_return_cancel` (naam mat takrao).

### Decision: Routing tracker — sequential stages, actuals on the order's stage rows (2026-10-19)
**Date:** 2026-10-19
**Kya:** Routing ka asli record `ProductionOrderStage` par hi (status / start / end / operator / qty in-out / scrap / machines used). Stages strictly ek ke baad ek. Reopen sirf aakhri Done stage. Forecast = planned end + delay (display only; scheduler / queue dates nahi badalte).
**Kyun:** Plan (stages, machines, ghante) pehle se order par snapshot hai; actual usi ke saath rakhne se plan vs actual seedha dikhta hai, alag table ki zaroorat nahi.
**How to apply:** Production output / Scrap module banate waqt stage ka `scrap_qty` aur `qty_out` (aakhri stage) input maano. Overlapping stages (pipeline) chahiye to start rule `_previous_stages` (routing/routes.py) me badlo.

### Decision: Production output — RM consumption, FG cost, one output per order (2026-10-22)
**Date:** 2026-10-22
**Kya:** Output post par order ka WIP me bacha poora RM `CONSUME` ho jaata hai (lot-wise, WIP average value). FG cost per unit = kul consumed value / Good qty. Scrap batch value 0. Ek order = ek Posted output; order Completed. Rework sirf record.
**Kyun:** User ne recommended defaults chune (FG output par, Good / Rework / Scrap, cost Good par, automatic consumption). Non-tech users ke liye kam fields aur routing se pre-fill.
**How to apply:** FG / Scrap ke liye alag ledger (`fg_batches` / `fg_movements`) — RM ledger (`stock_lots` / `stock_movements`) me product mat daalo. Sales dispatch `FGMovement` (type DISPATCH) likhega; tab output cancel guard khud kaam karega. Variance module `CONSUME` rows se actual lega.

### Decision: Scrap noted at routing stage; variance from CONSUME rows; process loss not stocked (2026-10-22)
**Date:** 2026-10-22
**Kya:** Scrap stage complete karte waqt (type + Saleable / Process loss). Saleable scrap output par Scrap warehouse me stock banta hai (value 0); Process loss sirf `ProductionOutput.loss_qty`. Variance = Actual - Planned, actual = `StockMovement` CONSUME rows (`ref_type OUTPUT`). Tolerance 2% constant.
**Kyun:** Double entry se bachne ke liye scrap ek hi jagah likha jaata hai (jahan hota hai); non-tech users ke liye kam typing. Scrap types DB master (CLAUDE.md rule).
**How to apply:** Scrap bechne wala Sales module `FGBatch(kind=SCRAP)` / `FGMovement` se dispatch kare. Naya scrap type dropdown me apne aap aayega. Variance ka tolerance badalna ho to `TOLERANCE_PCT` (ya master me laana).

### Decision: Demo tour in Gujarati, built into the ERP, user performs real steps (2026-10-22)
**Date:** 2026-10-22
**Kya:** `tour.js` guided tour (spotlight + Gujarati card), 6 chapters stock se variance tak; steps asli clicks / form submits se aage badhte hain; "Demo value bharo" buttons; demo shortcut sirf routing ke baaki stages ke liye.
**Kyun:** User chahta tha ki website par hi ek-ek cheez ka tour ho, steps asli me karke, Gujarati me, non-tech users ke liye.
**How to apply:** Naya module aaye to uska chapter `tour.js` me jodo aur `tour_test.py` (paths / selectors check) chalao. Tour asli data banata hai — live par sirf training ke liye. Selectors / ids badlo (jaise `#mo-form`, `.po-chev`) to tour toot sakta hai — `tour_test.py` ki selector list update karo.

### Decision: Rack = warehouse ke andar sirf naam, capacity nahi (2026-10-31)
**Date:** 2026-10-31
**Kya:** Client change #10 ka Rack master: ek rack ek warehouse ka hota hai, sirf naam (A, B, C / 1, 2, 3) + auto code RK-xxxx, capacity nahi. Same naam alag warehouse me chal sakta hai, ek warehouse me nahi. Soft-delete.
**Kyun:** Client ne bas itna kaha ki GRN / FG receipt par poochho "kis rack me" taaki lot hamesha mile; capacity ki zaroorat nahi boli. Khule sawaal ka recommended default liya (user ne "Rack master next" kaha); capacity baad me jod sakte hain.

### Decision: Material plan (30-din MRP) ke hisaab ke rules (2026-10-31)
**Date:** 2026-10-31
**Kya:** Client change #3 page `/material_plan` (sidebar Manufacturing -> Material plan), sirf padhta hai. Rules: (1) horizon 30 din (aaj se); (2) starting = **store (RM) stock** hi, WIP me gaya maal nahi; (3) aamad = Open / Partial PO ki baaki qty us din jis din PO ki expected date; **bina date wala PO ginta nahi** (alag "PO without date" warning), **beeti date wala PO aaj aaya maana** (overdue note); (4) zaroorat = queue ke orders ki baaki (issue na hui) qty, us **stage ki start date** par jisse recipe line juda hai (nahi to order ki start date); 30 din ke baad ka kuch nahi ginta; (5) lead time **Vendor par** (`vendors.lead_time_days`, optional, 0-365), material ka supplier = us material ke **sabse naye (Cancelled nahi) PO ka vendor**; (6) "PO kab tak dalo" = pehli kami ki date - lead time; late / soon (7 din) / plan; lead time na ho to "Set vendor lead time".
**Kyun:** Spec §28.3: queue ke 30 din ka stock + PO - orders = kami, aur per-supplier lead time (15-20 din) se "PO before <date>". Material-vendor ka alag link master abhi nahi, isliye last PO ka vendor supplier maana (simple, baad me material-wise preferred vendor jod sakte hain).
**Baaki:** "ek consolidated PO kai orders ke liye" button abhi nahi bana (alag step).
**How to apply:** Rack chunna GRN aur Production output (FG receipt) me jodna hai; lot / batch par rack_id nullable rakho (purane lots bina rack ke). Capacity maange to Rack me ek nullable column jodo.

### Decision: Client Round 3 (2026-10-26) — nayi business rules jo kabhi todni nahi (2026-10-27)
**Date:** 2026-10-27
**Kya:** Client meeting ke 12 changes (spec §28). Pakke rules: (a) **Plant ko party ka naam kabhi nahi dikhna** — production order print / screen par sirf Production Order Number; naam sirf Office / Sales / Accounts. (b) **Cost / price sirf Owner / main Admin** ko; baaki sab ke liye hide. (c) **Single-entry scrap** — operator sirf scrap likhe, good output system nikaale; melting ka scrap sirf casting ke baad (kadhai khali hone par). (d) **Lab QC + TC ke bina batch Ingot Casting me nahi jaa sakta** (hard gate); TC lot + party order se hamesha juda. (e) **Line = 8 stages ka poora set + apni machines; ek machine ek hi line me**; Queue se Process me bhejte waqt line chunni padegi; capacity se kam banao to reason mandatory. (f) **Tin / Lead Melting me jaate hain, Flux Prep me sirf flux + chemicals**; furnace capacity ke hisaab se lots. (g) **FG list Tally jaisi** — product + total qty, andar batch / party / Own Stock. (h) **Loss par sales bill owner approval ke bina nahi** (cost > rate, Rs 1 bhi).
**Kyun:** Client ka business-secrecy aur cost-control ka tareeka; user ke kehne par spec §28, `development.md` §14 aur tracker me likha.
**How to apply:** Naya module (Line Master, Lab QC, Sales) banate waqt in rules ko pehle dekho. Jab roles aaye tab (b) enforce karo. #8 se routing form badlega — tab Gujarati demo tour + audio (tour.js, narration, mp3) dobara banana hai. Build order abhi user ke OK ka intezaar.

### Decision: Live ERP ka test data reset (transactions hard-delete, masters soft-delete) (2026-10-23)
**Date:** 2026-10-23
**Kya:** Live portal par test transactions (PO/GRN/QC/bill/return/production order/stock) hata diye aur masters me test junk soft-delete; script `scripts/live_data_reset.py`, backup ke baad.
**Kyun:** User ko live par real jaisa, kam data (har master me 1-3 entry) chahiye tha taaki client ko demo dikhe; "no hard delete" rule masters / business history par hai — yahan user ne khud test transactions reset ka option chuna.
**How to apply:** Asli client data aane ke baad ye script kabhi live par mat chalao. Demo ke baad live saaf karna ho to script dobara (idempotent) — pehle backup lo.

### Decision: Demo ab Purchase Order se shuru hota hai, opening stock nahi (2026-10-22)
**Date:** 2026-10-22
**Kya:** Demo ka stock ab **PO -> GRN -> Inward QC -> Purchase bill** se aata hai (naya chapter `procure`, 34 steps); Opening stock demo me sirf end me samjhaya jaata hai. Inward QC me pehla lot poora manual, baaki lots ek shortcut button se (wahi route, sab test pass). Post bill ka confirm popup player khud accept karta hai.
**Kyun:** User ne kaha demo ek purchase order se lekar FG good banane tak poora dikhna chahiye taaki saari process relatively samajh aaye; baaki demo "bilkul sahi" hai isliye uska flow nahi badla.
**How to apply:** Procurement ke selectors (`#po-form`, `.btn-confirm-po`, `#confirm-po-form`, `tr.grn-row .btn-receive`, `#grn-form`, `tr.qc-row .btn-inspect-line`, `#inspect-form`, `tr.pi-row .btn-create-bill`, `#pi-form`) badlo to `tour_test.py` fail hoga aur demo toot sakta hai. Procurement page ki UI/rules badle (jaise bill me naya required field) to `prefill*` functions `tour.js` me update karo.

### Decision: 1-click auto demo with Gujarati voice, iframe player + pre-generated mp3 (2026-10-22)
**Date:** 2026-10-22
**Kya:** `/demo` player (iframe) tour ke steps khud chalata hai; awaaz pre-generated edge-tts mp3 (gu-IN-DhwaniNeural), parent page se play. Browser SpeechSynthesis use nahi kiya (Gujarati voice har device par nahi hoti) aur single-document audio isliye kyunki page-reload ke baad autoplay block hota hai.
**Kyun:** User ne kaha audio saath me ho, kuch karna na pade, ek click me poora demo.
**How to apply:** Naya step jodo to narration + mp3 dono banao (`tour_narration.py` + `build_tour_audio.py`). Selectors / ids badlo to `tour_test.py` fail karega — tour dono (manual + auto) usi step data se chalte hain.

### Decision (flow FINAL, build pending 'shuru karo'): Phase 0 Login + Roles/Permissions, Developer > Admin > Staff (2026-11-23)
**User ke 11 jawab (doc section 11):** View+Edit; Developer tay kare Admin ceiling; Users/Roles pages Staff role ko bhi de sakte (manager-staff rules 11.1); 6 starter roles; koi idle logout nahi; **login sirf mobile number**; audit sirf Developer; demo tour abhi rahega + production me hatana (go-live checklist); Admin sirf Developer banaye; stock adjustment approve alag permission Admin/Developer only; AI likhe + samjhaye (CLAUDE.md 0A override).

**Kya:** User ne kaha: Admin account users/roles/permissions manage kare; permission module-wise page par (sirf permitted page dikhe); ekdum simple role + UI; Admin ke upar hidden Developer (owner) jo Admin ko permission de; baaki baad me. Pehle (19 Oct) decide tha 'login Sales ke baad' — Sales live hai (20 Nov), ab trigger aa gaya.
**Flow:** `phase0_auth_roles_flow_2026_11_23.md` (research + 2 critics). Mukhya faisle (proposed): 47 page keys, deny-by-default guard, levels No access/View/View+Edit, Admin ceiling (Admin apne se zyada nahi de sakta), Developer sirf server CLI se, Admin sirf Developer banata hai, tour/demo env-flag, fail-closed secret key.
**How to apply:** Build se pehle user flow approve kare (11 open sawal doc ke section 9 + 10.10). Dashboard/routing/scheduler jaisa step-by-step, har step auto-test.

### Decision (BUILT + LIVE 23 Nov, commit fba789c): Dashboard cross-line Assign & Start — B0–B6 (2026-11-23)
**Kya:** Flow approve hone par B0–B6 local build + auto-test. Faisle jo doc se alag / naye: (1) combined melt me assign poora group ek saath target furnace par le jaata hai (pehle 'refuse in first cut' likha tha) — double-booking se bachne ke liye; (2) queue-only 'Plan here' sirf Released order par (frozen In-production order ki dates nahi badalti, un par sirf Start-time swap); (3) scheduler me Done stage ki machine aaj se free (`_held_until`), In progress / On hold aaj tak pakad ke; (4) har machine badlav `production_order_stage_machine_changes` me log (kinds assign / swap / left_out / queue), Cancel run plan wapas karta hai, 'queue' kind wapas nahi hota; (5) swap / eligible list: Active + capacity>0 + line chal rahi + busy nahi; (6) machine badalte hi stage capacity / planned hours / order totals dobara nikalte hain.
**Kyun:** Client rule — machine ek minute khali na baithe; line sirf order ka home label hai.
**How to apply:** Dashboard / routing start / scheduler chhedte waqt `dashboard_machine_assign_flow_2026_11_23.md` + `app/routing/assign.py` + `app/dashboard/assign.py` dekho. Migration c3d9a5e7f1b4 live par lag chuki (23 Nov).

### Requirement (ab BUILT + LIVE, upar Decision dekho): Dashboard se cross-line machine assign + start (2026-11-23)
**Kya:** Line 1 ka order apni busy machine ki jagah Line 2 ki **free same-stage machine** par dashboard se assign + start ho sake; agla stage apni planned machine (busy/clash ho to kisi bhi line ki free machine). Line = order ka home label, machine = asli resource. Client principle: machine/aadmi idle nahi (meeting 2, transcript line 133).
**Kyun yahan likha:** Ye pehle sirf C11 "proposed" tha (demo_changes line 109), 16 Nov ke agreed list (C8+C11+G14) me sirf stage-Start ka "Use this machine instead" aaya; dashboard wala hissa chhoot gaya aur dobara uthaya nahi gaya — user ne 23 Nov ko pakda.
**How to apply:** Ye ab build ho chuka hai; flow, 21 scenarios, bugs D1-D7 `dashboard_machine_assign_flow_2026_11_23.md` me hain. Dashboard / routing / scheduler chhedte waqt isko dekho.

---

## Session Log

*(Chhote updates jo Key Decisions jitne bade nahi hain, lekin future context ke liye useful hain. Naya entry sabse upar.)*

- **2026-11-25 — Accounts: fixed cost ka voucher (user ne "pehle fix karo" kaha).** Output post par Journal voucher: Dr Stock-in-hand, Cr **Fixed Cost Payable** (naya system ledger, Current Liabilities). Kyun: COGS batch cost (material + fixed) se pehle se banta tha par stock me fixed kabhi nahi jaata tha, isliye books stock ~2,353 kam tha. Ab profit nahi badla, stock + liability badhe. Restate / month Final / cancel par sirf farak ka naya voucher (`app/accounts/fixedcost.py`, hooks `costing/fixed.py` + cancel route). Migration `d3f7a2b9c1e5`; purane outputs ke liye `flask accounts-backfill`. Uncommitted, live nahi. Baaki: asli rent/salary payment manual voucher; output-free dino ka fixed cost.

### 2026-11-25 — Accounts demo rule (user ka kehna, bar bar yaad rakhna)
- Narrated demo me HAR form browser me khud type karna hai (PO, GRN, QC, bill, production order, issue, stages, output, dispatch, invoice, receipt, payment). Script se entry banana mana hai.
- Samjhana 10th ke student jaisa: kirana example, aur highlight karke 'yaha dekho -> account me yaha gaya'. Demo sirf DB copy par; kamiyan `accounts_gaps_2026_11_25.md` me likhna.
- Flux ka alag voucher zaroori nahi (stock ke andar hi shift); production voucher sirf fixed cost + scrap ke liye soch sakte hain (decision baaki).

### 2026-11-25 — "Who did it" (U1/U2/U4) done
- W1 = automatic `*_by_id` from the login user (U2, all modules); W2 = responsible person picked from Users dropdown, stored as `<field>_user_id` + text name snapshot (U4). Picker = active users with active role, Developer never offered, default = logged-in user, server re-validates. Developer's actions show as "Administrator" to everyone else. Old text rows unchanged. Flow doc: `user_in_erp_flow_2026_11_24.md` (12.7-12.12). Deploy notes: runbook section "Who did it". Hold-reason datalist in Routing is a reason list, not a person, so it stays.

### 2026-10-02
- **Sidebar masters grouping.** User ne bola "sare master ko proper arrange karo, related masters group karo" — pehle [`base.html`](app/templates/base.html:122) me Masters ek flat 15-item list thi. Ab usko chhote sub-groups me baant diya (Masters heading ke neeche, sub-label `text-[9.5px]` + `text-ink-faint/70` taaki top-level sections se halka rahe): **Common** (Units, Tax rates, Charges, States, Payment terms — har module me reuse hote hain), **Production** (Work stages, Machines — shop-floor setup), **Raw material** (RM categories → Raw materials), **Products** (Product categories → Products), **Storage** (Warehouses), **Partners** (Vendors, Vendor types, Customers — vendor type vendor ke saath). Har group ke aage ek Hinglish `{# #}` comment. Order/group sirf navigation ka hai — koi route/URL/model nahi badla, isliye FK/behaviour safe. **Verify:** `scratchpad/verify_sidebar_grouping.py` — sidebar ke saare 19 endpoints `url_for` + GET (har page base.html extend karta hai, isliye base ka Jinja compile bhi cover) → **38/38 PASS**.
- **Master auto-code takeover + data renumber.** User directive: baaki sab masters ka auto-code khud kar do, aur existing data ke codes bhi naye format me update karo. **Recipe (har master me same):** `generate_next_X_code()` — `X.query.order_by(X.id.desc()).first()` → `f"PRE-{last.id+1:04d}"`, empty → `PRE-0001`; list route `next_code` template ko pass; add route code khud generate karta hai (form se `code` ignore); edit route code chhoota hi nahi (immutable). Frontend: code input `disabled` + `value="{{ next_code }}"` (disabled input submit nahi hota, isliye route pe generation zaroori), focus name field pe, submit-validation se code check hata diya. **Prefixes:** WS-, MC-, RMC-, RM-, PC-, WH-, V-, C-. Manually-meaningful codes wale masters (Units, Tax Rates) auto se bahar rakhe. **Renumber:** naya code = `f"{PREFIX}-{row.id:04d}"` — yeh generator ke `max_id+1` se exactly match karta hai (verify ke `expected_next` se confirm: V-0009, C-0004, RM-0014, RMC-0009, WS-0008, MC-0006, PC-0006, WH-0006). `scratchpad/renumber_master_codes.py` two-phase chalata hai (pehle `TMP-*` unique, phir final) taaki unique-constraint collide na ho; DB backup `instance/erp.db.bak`. **FK-safe:** saare relationships integer `id` pe hain, code text kahin store nahi (grep confirm). **Verify:** per-master `scratchpad/verify_{work_stages,machines,rm_categories,raw_material,product_categories,warehouse,vendor,customer}_auto_code.py` → combined **104/104 PASS**.
- **Payment Terms Master (Step 0).** Naya simple master — `PaymentTerm` model (`payment_terms`: `code` String(20) unique auto `PT-0001`, `name`, `is_active`, `is_deleted`), migration `a3f1c7e92b40` (table create + count-guard + `op.bulk_insert` se purane 5 hardcoded options seed: Advance / Net 15 / Net 30 / Net 45 / Net 60 → codes `PT-0001`..`PT-0005`), screen `app/payment_terms/` (Vendor Types/Charges jaisa list/add/edit/toggle/soft-delete + search/All-Active-Stopped filter), `base.html` sidebar "Payment terms" link (Vendor types ke baad). Verify `scratchpad/verify_payment_terms_master.py` → **29/29 PASS**. *Note (migration chain incident):* jab main Step 1 pe kaam kar raha tha, user ne khud `flask db migrate` chalaya aur `2d072240cf0f_production_order_tables.py` bana (uska `down_revision = a3f1c7e92b40`). Isse chain linear ho gayi: `... → d4e6f8a0b2c3 → a3f1c7e92b40 (payment_terms) → 2d072240cf0f`. Mera payment_terms migration pehle hi apply ho chuka tha, isliye Step 1 migration ka `down_revision` = `2d072240cf0f` rakha.
- **Payment Terms FK connect (Step 1).** Migration `c9b2e5d47a18` (`down_revision = 2d072240cf0f`): teeno tables (`vendors`/`customers`/`purchase_orders`) ke liye same 3-step loop — `payment_terms_id` nullable FK add → purane text `payment_terms` ko `payment_terms.name` se match karke backfill (vendors 6, customers 3, POs 2) → purana text `payment_terms` drop (sab `batch_alter_table` me — SQLite). **Model:** teeno me `payment_terms_id = db.Column(db.Integer, db.ForeignKey("payment_terms.id"), nullable=True)` + `payment_terms = db.relationship("PaymentTerm", foreign_keys=[payment_terms_id])` (OPTIONAL). **Routes** (`app/vendors/routes.py`, `app/customers/routes.py`, `app/purchase_orders/routes.py`): `PaymentTerm.query.filter(is_deleted==False, is_active==True)` list pass; add/edit me `payment_terms_id = request.form.get('payment_terms_id', type=int)` + valid-term check (blank allowed), store. **Templates:** teeno forms ka select `name="payment_terms_id"` + `<option value="">Select terms… (optional)</option>` + `{% for pt in payment_terms %}` loop; display `v.payment_terms.name` (View) / `v.payment_terms_id` (Edit data attr). **PO auto-fill:** vendor option pe `data-terms="{{ v.payment_terms_id or '' }}"`, JS seedha id set karta hai (pehle name/text se hota tha). Blank default — "Net 30" apne aap select nahi hota.
- **Payment Terms FK verify (Step 2).** `scratchpad/verify_payment_terms_fk.py` → **59/59 PASS** — schema (teeno me `payment_terms_id` present, purana text gone), backfill integrity (har non-null id valid master row; v=6/c=3/po=2), teeno list dropdown master se (Net 30 present, purana `name="payment_terms"` gone), Vendor add-with/without/invalid + edit change + clear-to-NULL, Customer add-with/invalid + edit change, PO vendor option `data-terms=<id>` (auto-fill source) + PO add-with-terms stored, master rename turant list me reflect, soft-deleted term add pe reject + dropdown se hidden, test data cleanup (master still 5).
- **Vendor Type Master (Step 0).** Naya simple master — `VendorType` model (`vendor_types`: `code` String(20) unique auto `VT-0001`, `name`, `is_active`, `is_deleted`), migration `b7e4c2a91f38` (table create + `op.bulk_insert` se purane 5 dropdown options seed: Raw Material Supplier, Job Worker / Sub-contractor, Transporter, Service Provider, Other → codes `VT-0001`..`VT-0005`), screen `app/vendor_types/` (Charges jaisa list/add/edit/toggle/soft-delete + search/All-Active-Stopped filter), `base.html` sidebar "Vendor types" link (States ke baad). Verify `scratchpad/verify_vendor_type_master.py` → **14/14 PASS**. *Note (migration head incident):* mera `down_revision` pehle `876d69d19d4a` tha jo ek duplicate head bana raha tha; `flask db heads`/`flask db current` se pata chala asli tip `f5b57613d924` (Product recipe chain) hai → `down_revision` rebase karke chain linear banayi, phir `flask db upgrade` SUCCESS.
- **Vendor ↔ Vendor Type connect (Step 1).** Migration `d4e6f8a0b2c3` (`down_revision = b7e4c2a91f38`): `vendor_type_id` nullable FK add → purane text `vendor_type` ko `vendor_types.name` se match karke backfill (5 vendors → Raw Material Supplier, 1 → Transporter) → purana `vendor_type` text drop (sab `batch_alter_table` me — SQLite). **Model:** `Vendor.vendor_type_id = db.Column(db.Integer, db.ForeignKey("vendor_types.id"), nullable=True)` + `vendor_type = db.relationship("VendorType", foreign_keys=[vendor_type_id])` (OPTIONAL). **Route** `app/vendors/routes.py` (full rewrite): `VendorType.query.filter(is_deleted==False, is_active==True)` list pass; add/edit me `vendor_type_id = request.form.get('vendor_type_id', type=int)` + valid-type check (blank allowed), store karta hai. **Template** `vendors.html`: dropdown `name="vendor_type_id"` + `<option value="">Select type… (optional)</option>` + `{% for vt in vendor_types %}` loop, View button `v.vendor_type.name`, Edit button `v.vendor_type_id`, JS default `|| ''`.
- **Vendor Type FK verify (Step 2).** `scratchpad/verify_vendor_type_fk.py` → **32/32 PASS** — schema (text column gone), backfill counts (5 RMS + 1 Transporter), dropdown master se, add-with-type + add-without-type (=NULL/optional) + invalid-id reject + edit change + clear-to-NULL, master rename turant list me reflect (relationship live), soft-deleted type add pe reject + dropdown se hidden, test data cleanup.
- **State Master seed.** Migration `fd2c563b95f7` (`down_revision = ccde7d8289e6`): `op.bulk_insert` se 36 states/UT deterministic ids `1..36` → codes `ST-0001`..`ST-0036` + GST 2-digit codes, count-check guard (table bhara ho to skip), downgrade code-list se delete. `flask db upgrade` SUCCESS; DB verify 36 rows (Gujarat `ST-0011`/`24`, Delhi `ST-0009`/`07`, Maharashtra `ST-0021`/`27`, Goa `ST-0010`/`30`). `scratchpad/verify_states.py` me safety guard (poori table delete karti thi → seed hone par abort).
- **Vendor ↔ State connect (Step 1).** Migration `f06cb680a4a6` (`down_revision = fd2c563b95f7`): `state_id` FK add + text→id backfill (`states.name` match) + purana `state` drop. `Vendor.state` ab `State` relationship. Route/template `State.query` se dropdown (`value=s.id`), add/edit me valid-State check. PO ka intra/inter-GST compare ab `.state.name`. Verify `scratchpad/verify_vendor_state_fk.py` → 19/19 PASS.
- **Customer ↔ State connect (Step 2).** Migration `454d9cf33d9d` (`down_revision = f06cb680a4a6`): `state_id` FK add + text→id backfill (`states.name` match) + purana `state` drop. `Customer.state` ab `State` relationship. Route/template `State.query` se dropdown (`value=s.id`), add/edit me valid-State check. Saath hi Step-1 ka ek slip fix: `vendors.html` View button ab `state.name` dikhata hai (pehle numeric id dikha raha tha). Verify `scratchpad/verify_customer_state_fk.py` → 19/19 PASS.
- **Branch ↔ State connect (Step 3).** Migration `876d69d19d4a` (`down_revision = e25170ba9a71` — beech me Product Category attribute-fields ka migration aa gaya tha, chain linear): `state_id` FK add + text→id backfill + purana `state` drop. `Branch.state` ab `State` relationship. `app/warehouses/routes.py`: `State.query` list pass, `warehouses_branches_add` ab `state_id` + valid-State check (JSON error). `warehouses.html` inline branch form select ab `value=s.id`, JS `fetch()` formData `state_id` bhejta hai. `purchase_orders.html` ka intra/inter GST compare `o.warehouse.branch.state.name` + `w.branch.state.name` ho gaya. Verify `scratchpad/verify_branch_state_fk.py` → 19/19 PASS.
- **Step 4 — `INDIAN_STATES` cleanup.** `app/constants.py` se hardcoded 36-states ki list hata di; ab single source of truth `State` Master hai. Koi runtime importer nahi tha (grep confirm — sirf comments/seed-migration docstring me naam tha). Smoke test `/vendors`/`/customers`/`/warehouses`/`/states`/`/purchase_orders` sab 200.
- **Step 5 — Final verify (47/47 PASS).** `scratchpad/verify_state_fk_all.py`: SQLAlchemy `inspect` se schema (teeno me `state_id`+`states.id` FK present, purana text `state` gone; `INDIAN_STATES` import nahi hota) → teeno add (valid `state_id`) + relationship → Vendor/Customer edit Gujarat→Delhi → **State rename** Gujarat → "ZZ Gujarat Renamed" (State Master edit route) → id/count unchanged, teeno relationships + Vendor/Customer list + Branch dropdown naya naam dikhate, PO page 200 → revert → test data cleanup. **State-FK plan (Step 0→5) complete.**
- **Aage (optional):** State delete-guard — jo State kisi Vendor/Customer/Branch me use ho rahi ho usse soft-delete na karne dena.

### 2026-10-01
- Product recipe UI + save aage badha. RM flags (`is_base_metal` / `is_core_flux`) mutually exclusive buttons. Migration `631aec3a18e5` ko `server_default=sa.false()` chahiye tha (SQLite NOT NULL without default fail).
- `products_add` = Product + default variant + recipe lines. `products_variants_edit` user ne type kiya: attributes update + recipe replace. Variant modal pe product jaisa flow preview (order qty / weight / material qty).
- Abhi baaki: `products_variants_add` recipe save, phir `products_edit` (default variant attributes + recipe). Product add ka soft-deleted restore abhi variant/recipe nahi banata.
- **State Master complete** (Phase 1 client-requested addition; user ne "pura master tum banado" bola — is master me learning mode off): `State` model + `states` table, migration `ccde7d8289e6`, `app/states/routes.py` (auto `ST-0001`, GST 2-digit validate, duplicate-GST check, soft-delete + same-code restore), `states.html` (Charges jaisa UI + search + All/Active/Stopped filter), `base.html` sidebar link. Verification 25/25 PASS.
- **Charges clean-up** (user ne "wo bhi kardo" bola): `charges_list` me `is_deleted == False` + `active_nav='charges'`, `charges_add` restore branch ka `db.commit.session()` typo → `db.session.commit()`, `charges_edit` ka missing-name crash guard. Verify `scratchpad/verify_charges_fix.py` → 5/5 PASS.

### 2026-09-17
- **Inline list Add + Manage:** Raw Material / Product Category aur Warehouse Branch pe form me hi `+ Add` + `Manage` (rename / soft-remove). Shared helper: `mockups/assets/erp-list-picker.js`. Hard-delete nahi.
- **Warehouse Master gap-fill:** Stock/transfer/issue screens warehouse names use kar rahe the lekin master nahi tha. Spec §4.1 pehle se require karta hai. Mock: `mockups/warehouse_master.html` (type RM/WIP/FG/SCRAP/QC_HOLD + branch + location + active). Sab sidebars me Masters → Warehouses link.

### 2026-09-15
- User ne apna background clarify kiya: sirf thoda Flask aata hai, React/Laravel/JS nahi aata, dost Laravel jaanta hai but usse permanently dependent nahi hona chahta. Yeh context tracker/memory/CLAUDE.md teeno me capture kiya gaya hai.
- `development.md`, `tracker.md`, `memory.md`, `CLAUDE.md` — yeh 4 project-management files banayi taaki multi-session project ka context kabhi na khoye.

### Decision: Sales module flow — ek document (Quotation = Sales Order), step-by-step (2026-11-18)
**Kya:** Sales ek ek chhote step me banega, har step ka live demo, aakhir me poora flow live demo. Flow: Quotation -> customer Approved -> Finalize (party ka PO no + PO copy + final rate + payment / delivery terms) -> Production order seedha queue me (Draft / Needs planning) -> Dispatch (partial, extra free stock se) -> Invoice (+ loss gate) . Quotation aur Sales Order alag document nahi: Finalize par wahi document "Order" ban jaata hai. Kai products = har product ka alag production order. Revision same number ke andar (R1, R2). Approval abhi office manually mark karta hai.
**Kyun:** user ko simple / easy chahiye; spec §10 aur §28.11-28.12 me do alag document the, par ek hi rakhne se double entry nahi hoti. FG stock hone par sirf kami banana ("Cover from stock") Dispatch step ke saath judega.
**S1.2 decision (18 Nov):** Draft quotation = seedha Edit (revision nahi, kyunki customer ko abhi gayi nahi). Sent quotation = Revise: R1, R2 (reason zaroori, purana roop snapshot me, auto diff, wapas Draft). Approved / Rejected / Cancelled kabhi nahi badalti. Customer edit me nahi badalta. Print A4 letterhead me, internal note nahi.
**S2 decision (18 Nov):** Finalize = Approved quotation -> customer PO no OPTIONAL (user: PO ke bina bhi chalega; + copy, duplicate refuse) + final rate / qty (change = revision) + terms -> har product ka Production order Draft / Needs planning seedha (shared `build_order`), 2+ products ek bundle, all-or-nothing, status Ordered. Link quotation_line.production_order_id (plant ko party ka naam nahi). Order date = aaj (IST), needed-by quotation se. FG stock se 'Cover from stock' (sirf kami banana) Dispatch step me judega, Finalize hamesha poori qty ka order banata hai.
**S3 decision (18 Nov):** Dispatch = Ordered quotation ka maal bhejna (Sales > Dispatch, tabs To dispatch / Dispatched / Cancelled). Challan DC-<saal>-NNN (delivery_challans + delivery_challan_lines; line me batch, qty, unit_cost for later loss gate, from_own_order). Qty editable, partial theek (baaki pending), extra sirf FREE stock se (jo kisi aur Ordered line ke liye reserved nahi). Allocation: pehle is order ke apne batches (purana pehle), phir free stock. Reserved = min(pending of owner line, batch balance). FG stock ledger me DISPATCH row (qty minus, ref DC); Cancel challan = reversal rows (kuch delete nahi), reason >= 3 chars. Dispatch status (Not / Partly / Dispatched) stored nahi, computed. Challan print A4, price nahi, Dispatched by / Received by signature. Finished goods page par har batch 'For <customer> · QT' ya 'Own stock'. Migration e6b8d0f2a4c5.
**S4 decision (18 Nov):** Invoice = dispatch (challan) hue maal ka bill, order qty ka nahi; extra bheja to uska bhi bill (user: 'free ka maal nahi'). 'Free stock' ka naam UI me 'Extra stock' kiya. Rate / discount / GST quotation se, invoice par rate + discount editable. Charges sirf quotation ke pehle invoice par. Loss gate (spec 28.12): discount ke baad bhaav < challan-line ki asli cost (weighted) => 'Waiting approval' (ledger / print nahi), Owner approve with reason => Posted; cost / loss numbers sirf Waiting tab + Owner dekhe (roles aane par). Customer ledger Dr = current_balance minus. Cancel = ledger reverse + challan free. Quotation par 'price below cost' warning abhi nahi (parked). Migration f2c7e9a1b3d5.
**Cost rule (18 Nov):** FGBatch.unit_cost = sirf MATERIAL cost; asli kharcha = material + fixed overhead (output.fixed_cost_total, app/costing/fixed.py product_cost_per_unit). Loss gate + quotation 'price below cost' warning POORI cost use karte hain (app/costing/full_cost.py). Quotation warning = sirf chetavni (rokta nahi), andaaza = us product ki sabse nayi Posted output ki cost; kabhi bana hi nahi to warning nahi. Cost ke number abhi sab Sales users ko dikhte hain — roles aane par Owner-only.
**S5 decision (19 Nov):** Payments = customer Receipt (Sales > Receipts) + Payment modes master (hardcoded list nahi, Payment terms jaisa). Bill-by-bill: ek receipt kai invoices ke against (oldest first auto-fill, editable), baaki On account (advance) jo baad me apply ho sakta hai. Customer ledger Cr on post, reverse on cancel. Sirf Posted invoice par paisa lagta hai, outstanding se zyada nahi. Paisa laga invoice cancel nahi hota (pehle receipt cancel). Bank / cash ledger posting Accounting phase me (abhi sirf customer ledger, purchase invoice jaisa). Migration a3d8f1b5c7e9.
**S6 decision (19 Nov):** Receivables aging = Sales > Receivables. PaymentTerm.days (Credit days, master me; khaali = due on invoice date) + SalesInvoice.due_date (bill banate waqt quotation ke terms se freeze, baad me master badalne se nahi badalti). Buckets: Not yet due / 1-30 / 31-60 / 61-90 / 90+ (late days = as-on date - due date). Advance (On account) buckets se minus nahi hota, alag column. 'Other' = ledger me wo hissa jo invoice se nahi (opening balance) — bina due date, alag dikhta hai taaki Net hamesha customer ledger se match kare. As-on date user badal sakta hai (sirf din shift hote hain, paisa current baaki wala). Migration b4e9a2c6d8f1.
**S7 decision (19 Nov):** Sales Return = Credit Note (CN-<saal>-NNN), sirf Posted invoice ke against, qty <= invoice ka bacha returnable. Credit = qty x (rate discount ke baad) + invoice line ka GST; invoice ke charges wapas nahi. Customer ledger Cr (lena kam). Achha maal usi batch (challan row) me wapas FG stock (SALES_RETURN, challan ki cost), batch-wise baant ke; damaged maal stock me nahi, par credit milta hai (Scrap me daalna parked). Invoice outstanding = total - paid - credit, 0 se neeche nahi (extra = customer ke paas credit, ledger me dikhta, aging 'Other' me negative). Invoice cancel tab tak nahi jab tak credit note active; credit note cancel tab tak nahi jab tak wapas aaya maal stock me na ho (dobara dispatch ho gaya to refuse). Migration c5f0b3d7e9a2.
**S8 decision (19 Nov):** Customer statement = Sales > Statement, sales documents se (Posted invoice Dr; receipt / credit note Cr), running balance, period opening = customer opening balance + pehle ke docs; ledger ke 'other' asar opening me taaki closing hamesha ledger se mile. A4 print. **User rule (19 Nov): Account module (vouchers, bank, COGS, GST returns) baad ke phase me aayega, abhi sirf Sales banao — par design aisa rakho ki baad me jude (posting ek function me, koi hardcoded accounting shortcut nahi).**
**How to apply:** S1 Quotation + S1.2 revisions / print + S2 Finalize + S3 Dispatch + S4 Invoice + S5 Receipts + S6 Receivables aging + S7 Sales returns + S8 Customer statement bane (app/quotations, app/dispatch, app/sales_invoices, app/receipts, app/aging, app/sales_returns, app/customer_statement). Agla: E-invoice / E-way bill / payments / sales return, ya quotation price-below-cost warning. Quotation line me product sirf sellable (active, output_rm_id khaali). Rate / GST app/tax.py se; IGST jab customer ka state pehli active Branch ke state se alag.


### Decision: Demo ke baad 4 findings (20 Nov 2026) — PO Draft + planner qty, PO type, dispatch source, invoice charges
- **PO (fix_list #11/#12) — FINAL design (20 Nov, user ne 5 sawalon ka "haan" kaha; purana "Quantity to make in Plan drawer" design REPLACED):**
  - **Extra % = extra PIECES**, scrap nahi: `planned_qty = customer qty x (1 + extra%)` (pieces me upar round). Scrap / wastage ka cushion SIRF material-wise **Spare %** (order form ka raw material table). Purana C18 "metal-only extra" hata. Extra pieces FG me unreserved Extra stock; Short card tabhi jab good < customer qty.
  - Production order form me **"Made for"**: Against quotation (QT number picker, qty = customer qty, extra % se extra) ya Stock order (no quotation). Quotation chuni to `QuotationLine.production_order_id` set (wahi ek link). PO ka type naya column nahi: "For QT-…" ya "In-house stock".
  - Finalize par har line: "Make" ya "In-house stock" (PO nahi banta, stock kam ho to refuse). Make ka PO **"Needs review"** (`reviewed=False`): **wahi Production order form** review mode me khulta hai, "Confirm order" ke baad hi Plan / Release (server par gate). Plan drawer me sirf line / machines / dates. Product master "Extra % (extra pieces)" = default.
  - **Lesson (user ne daanta):** naya step design karne se pehle memory.md + demo_changes + tracker + masters PURA padho; yahan C1 / C18 / meeting-2 #6 ke entries missing the isliye galat design bana tha (neeche ab likhe hain).
- **Dispatch (#13):** user batch chun sakta hai. Apna order / in-house = bina reason; doosri quotation ka reserved maal = reason zaroori, aur wo line ke pending balance tak. Donor quotation par reserved ghatta hai (short apne aap), note dikhta hai. Cost batch ke saath chalti hai. Challan line par `source_kind` (own/free/borrowed) + donor + reason (migration d6a1c8e2f4b3). Owner approval Phase 0 (roles) ke baad.
- **Invoice charges (#14):** editable + naye add, quotation / purchase invoice jaisa; GST rule purana (items ke value-anupaat).
- **Process:** user ka rule — har step ke baad demo nahi, sab ban jaye to ek full-flow test demo. Sab UNCOMMITTED.

### Decision: Production planning (C1, 16 Nov) + order form (meeting 2 #6) + short qty (C18) — yaad dilane ke liye (20 Nov likha)
- **Meeting 2 #6:** Production order FORM me line / machine nahi chunte (order daalne wale sales / accounts ko inki jaankari nahi); order `planning_later=1` se andaze ke machines ka plan leta hai, "Expected delivery date" preview (`/production_orders/expected`, rollback) form me dikhta hai. Asli line + machines Production manager Production planning page par chunta hai (`plan_confirmed`); Release tabhi jab plan pakka.
- **C1 (16 Nov):** Production planning page = Plan, Release, queue (up/down/Make first), Reschedule, Start (line chuno), Cancel; Production order page = sirf order daalna + status + Print. Tabs: Needs planning / Ready to release / Released & running / Tomorrow's plan.
- **C18:** order complete hone par good < ordered ho to "Short by N" aur 3 raste: Cover from stock / Make balance order / Closed as is (reason). (Purana "Make extra for scrap" is 20 Nov ko extra-pieces design se badal gaya, upar dekho.)

### Decision (20 Nov 2026): Spooling = unit conversion stage (fix_list #2)
**Kya:** Work stage master tick `counts_pcs` ka naam/matlab ab "Unit conversion stage (KG → PCS)": jis stage me unit badalta hai (KG aata, PCS nikalta) wahan tick; us stage ke baad sab stages PCS me ginte hain, KG sirf reference. Spooling par data se ON (migration `b2f7d4a9c6e1`). Code me koi stage naam hardcode nahi. **Kyun:** user: "Spooling ke baad maal PCS me hi count hota hai, tick on/off ka sawal hi nahi; stage master me conversion wale stages dynamic hon." Asar sirf PCS-unit product par (KG product pehle jaise).

### Decision (20 Nov 2026): fix_list #4 / #5 / #7 — lab correction, scrap tick, running order cancel
- **#4:** Lab test me correction metal (jaise 0.5 KG Tin) Done stage ke `qty_in` aur `qty_out` me jodta hai, isliye agle stage ka input = pichla output + correction; routing form alag line dikhata hai. Agla main stage start ho chuka ho to correction refuse (kyunki metal asal me melt me hi gaya, aage ka weight badal chuka). **Kyun:** metal physically melt me gaya, cost badhi par output nahi badh raha tha.
- **#5:** Work stage master me positive tick "Scrap can be recorded at this stage" (default ON). Purana "No scrap" tick isi se replace (column `no_scrap` wahi, ulta meaning). Migration `a1e6c3d8f2b7` sab stages par scrap allowed. **Kyun:** Wire drawing me tootna asli scrap hai, rokna theek nahi.
- **#7:** In production order cancel tabhi: koi Posted output nahi, koi stage In progress/On hold nahi, issued material poora return. Warna message. Poora cancel (finished order, FG, dispatch tak) abhi **nahi** banaya — risk zyada. Cancel par stages melt group se detach, quotation line free.

### Decision (20 Nov 2026): same din ke outputs par fixed cost ek hi baar baantna
**Kya:** Din ka fixed kharcha (mahina / working days) us din ke saare 'Approx' outputs me KG ke hisaab se ek common rate par bantta hai. Naya output aaye ya output cancel ho to us din ke pehle Approx outputs restate hote hain (`app/costing/fixed.py restate_day`). Final (mahina finalise ho chuka) outputs kabhi restate nahi hote; jo output bina fixed cost ke bane (period tab tak set nahi tha) wo bhi nahi.
**Kyun:** Pehle pehla output poora din ka kharcha le leta tha aur doosra apna hissa bhi, to din ka total kharcha > actual (fix_list #9). User ne 'haan fix kar' kaha. **Dhyan:** 'recorded batch ki cost kabhi nahi badalti' rule ab sirf Final/mahine-ke-baad par poora lagta hai; same-din Approx batch ki cost din ke andar badal sakti hai. Invoice line ka unit_cost (loss-gate snapshot) nahi badalta.

### Nrupex re-theme + masters unified (2026-11-24, uncommitted)
**User ne kaha:** web ka colour theme logo jaisa (audit pehle), UI/UX improve; phir 'product master jaisa baki masters me bhi'.
**Faisle:** accent = royal blue #0B5BEF (azure #00A0F8 sirf gradient/glow — text ke liye 2.8:1 fail), ink near-black #0B1220, cool greys. Colours SIRF `app/static/js/theme.js` me (Tailwind tokens + CSS vars); tokens: accent/info(cyan)/done(violet)/success/warning/stop/neutral/cat1-7. Meaning rules: running=accent, pending/low stock/partial=warning amber, inactive/cancelled/short-closed=neutral grey, red sirf breakdown/rejected/overdue/loss/destructive, settled(Ordered/Credited)=violet, categorical (warehouse type, icons, Gantt)=cat tokens. Print accent = logo blue #0A3CA6 + print-color-adjust. Masters row actions = `_row_actions.html` macros + `erp-view.js` (generic read-only drawer; raw_materials/vendors/customers keep own richer drawer). Status text Active/Inactive (not In use/Stopped). **Open:** customers/vendors/warehouses me Delete route nahi (add karna ho to soft-delete route + permission), machines me status badge + picker duplicate, logo PNG opaque (transparent/SVG chahiye), docket.py short-closed red/open green vs screen, inventory/routes.py scrap tone 'bad' red (SCRAP neutral hona chahiye), confirm dialogs variant text-matching stopgap.

- **2026-11-26 — Dashboard v2:** user ne cards-only Overview reject kiya. Dashboard me trend (period filter, KPI delta, chart), paisa (cash, aging), aur kaam (attention, orders, reorder) chahiye. Charts bina library (HTML/CSS/SVG), read-only, har panel apni page permission se. Sales GST ke bina. Plan: `dashboard_flow_2026_11_26.md`.

- **2026-11-26 — Deploy tarika (user ka faisla):** hamesha `git push` GitHub par -> server par `git pull` -> migrate -> restart. Git bundle NAHI banana.

- **2026-11-28 — Print / slip ke "by" fields me naam + user code (user ka faisla):** har print par "Naam (USR-0003)". Developer ka bhi ASLI naam aata hai — pehle wala niyam ("print par Developer = Administrator") sirf in fields ke liye BADAL gaya; screen par purana niyam waisa hi. PO: Prepared = banane wala, Approved = confirm karne wala. Production order: Approved = release karne wala. Invoice / quotation / receipt / credit note / statement me naya "Prepared by". Helper `auth/service.print_name`.

### Decision: Point 14 / T5 - Tally reports: perpetual stock ke saath P&L me Opening/Closing stock line nahi
- **Date:** 2026-12-09
- **Kya:** Tally-style Day Book / TB / Group Summary / Ledger / P&L / BS bane (/tally/r/...). P&L: Direct Expenses (COGS ledger) + Sales Accounts se Gross Profit, phir Indirect se Nett Profit; Balance Sheet me Profit & Loss A/c line left side me, difference hamesha 0.
- **Kyun:** Books perpetual hain (purchase = Dr Stock-in-hand, bikri par Dr COGS / Cr Stock). Opening + Purchases - Closing wali Tally line dikhane se accounts badal jaate; wo sirf presentation hai, T6 (Sales/Purchase) me Stock Summary ke saath karenge. Tab tak P&L ke neeche note likha hai.
- **Date input:** F2 period me '1-4-26', '15-12', '9 dec' sab chalta hai (tally.js T.parseDate, voucher date bhi wahi use karta hai).


### Decision: Point 14 / T6 - Sales / Purchase Tally me 'front' ke roop me; purane Accounts menu sidebar se chhupe
- **Date:** 2026-12-09
- **Kya:** F8 / F9 Sales / Purchase register hain (Day Book type filter), voucher display me item-wise detail. Naya bill abhi bhi Quotation -> Dispatch -> Invoice se. Accounts ke purane menu (Chart of accounts, Vouchers, Ledger statement, Reports, Payables, Receivables) sidebar se chhupe (registry.SIDEBAR_HIDDEN); Vendor payments / Receipts rakhe.
- **Kyun:** Seedha Tally-style bill banane me stock, COGS, loss gate, dispatch dobara banane padte (accounts + inventory badalte). Vendor payments / Receipts bill ke against paisa jodte hain; Tally ka bill-wise reference (T1c) bane bina inhe hatane se Outstandings galat ho jaate. User ne kaha 'Sales + Accounts Tally se manage' - isliye Tally me seedha entry agla bada step ho sakta hai, user se confirm karke.


### Decision: Point 14 / T1c - Bill-wise details sirf Receipt (customer) aur Payment (vendor) me, alag table se
- **Date:** 2026-12-09
- **Kya:** voucher_bill_refs table; On-account advance store nahi hota, voucher entry minus refs se nikalta hai. Purane SalesReceipt / VendorPayment documents ke allocations jaise the waise chalte hain; naye refs unke saath jodkar invoice.paid banta hai.
- **Kyun:** Tally ka Agst Ref wahi hai; alag table rakhne se manual voucher ka Alter / edit log / numbering waisa hi rehta hai aur Outstandings purane hisaab se hi chalte hain. Journal me bill-wise abhi nahi (zaroorat aane par).

### Decision: Point 14 / T6 - Sales, Credit note, Purchase, Debit note Tally ke andar (purana 'front' tareeka badla)
- **Date:** 2026-12-09
- **Kya:** F8 / Ctrl+F8 / F9 / Ctrl+F9 screens Tally me; peeche wahi billing / returns / purchase code (stock, COGS, loss gate, vouchers). Quotation (=Sales Order), Dispatch (=Delivery Note), Profit, Purchase Orders sidebar me alag rahe. Purane Invoices / Sales returns / Statement / Purchase invoice / Purchase return menu sirf sidebar se chhupe (URL + permission chalu, undo = registry.SIDEBAR_HIDDEN se hatana). Purchase bill Tally se seedha Posted banta hai (Draft step nahi); pehle ke Draft bill F9 me chun kar post hote hain. Cancel = voucher display me Alt+X.
- **Kyun:** User ne kaha 'standard rule: jo Tally me aata hai wo Tally me hi rakho'. Purane code ko reuse karne se stock / loss approval / GST ka hisaab dobara nahi likhna pada aur purane pages ke saath data mel khata hai.

### Decision: Return pehle Store maangta hai, Credit / Debit note accountant banata hai
- **Date:** 2026-12-10
- **Kya:** Naya page Inventory -> Return requests (permission key `return_requests`). Store sirf bill + qty + reason deta hai; stock aur accounts tab badalte hain jab accountant Tally -> Return Requests se note banata hai. Accountant reject bhi kar sakta hai; bina request ke seedha Credit / Debit note banana bhi chalu hai. Shortcut keys TallyPrime wali: Credit note Alt+F6, Debit note Alt+F5.
- **Kyun:** User ne kaha 'store wale batayenge ki itna maal return karna hai, uski debit note banado, fir accountant wo kaam karega aur maal wapas jayega'.

### Decision: GSTR-1 JSON aur Excel (3.5)
- **Date:** 2026-12-14
- **Kya:** Export GSTR-1 screen se. JSON ke field naam community sources se (GSTN ka official sample nahi mila), version "GST3.2.4" - portal / offline tool par jaancha nahi. Amendment JSON me jaan-boojh kar nahi (portal par haath se, Excel me milte hain). "Needs correction" ya kharab HSN ho to JSON nahi banta. Excel apne chhote writer `app/xlsx.py` se, koi nayi library nahi.
- **Kyun:** Galat file portal par chadhne se behtar hai file na banna; nayi dependency live server par install karni padti.

### Decision: GST rate "is tareekh se lagu" (3.6)
- **Date:** 2026-12-14
- **Kya:** Rate ki history product par hai (Tally ke stock item jaisi), tax rate master par nahi. Sales bill apni tareekh ka rate leta hai aur line par copy karta hai, isliye bane hue bill nahi badalte. Jis product par tareekh wala rate ho uska GST Product master se nahi badalta. Kisi document par laga tax rate ka % lock hai (naya slab banao). Kharid par rate haath se.
- **Kyun:** GST badalne par aam taur par maal ek slab se doosre me jaata hai. Pehle slab ka % badalne se purane bill ka GST bhi badal jaata tha.

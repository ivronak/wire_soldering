# Tally: client ki maang aur hamare paas kya hai (10 Dec 2026)

**Source:** meeting recording `20261210_143924.m4a` ka transcript (68 min, Gemini se).
**Kaun kaun:** **Pradeep bhai** = client / owner (transcript me "Client"), **Ketanbhai** = unke accountant, **Hardik** = hum. Team lead **Ronak sir** alag hain. Transcript me [34:15] aur [35:00] par "Pradeep" naam se jo likha hai wo label galat hai.

---

## 1. Client ka asli maqsad (ek line me)

> Tally jaanne wala koi bhi ladka login kare to pehle din se kaam kar sake. Usko lage ki ye Tally hi hai. [54:13, 59:54]

Accountant chhod ke jaye to naye ko sikhana na pade.

## 2. Usool jo client ne tay kiye

| Usool | Kab bola |
|---|---|
| Data ek hi rahe (wahi database), bas **dekhne ke do tareeke**: hamara ERP aur Tally view | 49:13, 52:44, 56:34 |
| **Vendor / customer Tally se hi add ho.** Client ka sujhav: ERP master ka "Add Vendor" button band kar do | 49:13 - 54:08 |
| GST number / mobile se **duplicate pakda jaye** | 49:13 |
| **Purchase Order aur Quotation Tally se NAHI banenge.** Accountant sirf dekhe (view only) | 51:26, 55:11, 62:57 |
| Tally sirf accountant ko. Purchase / Sales wale hamara ERP hi chalayenge | 52:05, 56:30 |
| List number se nahi, **naam se (A-Z)** dikhe, jaise Tally me | 50:40, 52:44 |
| **Taxation (GST) sabse zaroori.** "Wahan takleef padi to poora account zero" | 07:03, 25:42, 64:31, 68:03 |
| Pehle har point likho, seedha code mat badlo | 52:44 |

---

## 3. List: hai / adhura / nahi hai

> **Update 14 Dec 2026** (neeche ki "Haal" column 10 Dec ki hi hai). Ye local computer par bana hai, **live par nahi**, aur client ke TallyPrime se milaya nahi gaya. Kram-war haal `tracker.md` aur checklist me.
>
> - **Ab ban gaya:** A1, A2, A3, A4, A5, A6, A8 (party master Tally se; A9 ka "for Expenses" sub-group khud banana padta hai) · B2, B4, B5 (voucher entry) · C1 - C7 (GSTR-1, 3B, 2B milaan, annual computation, rate tareekh se) · D2 - D6 (reports) · E5 (PO / Quotation sirf dekhne ke liye; Accountant ko Quotations ka View dena padega) · G1 (15 Dec: Tally view ki har report **Alt+P** se print aur **Alt+E** se Excel / PDF; file party ya bank ko khud bhejni padti hai, seedha bhejna G2 hai) · G4 (pichhla rate aur margin, Tally Sales voucher me) · G5 (HSN se GST rate).
> - **15 Dec, Tax Invoice:** Sales bill ab TallyPrime ke dhaanche me bhi chhapta hai (Consignee / Buyer dabbe, HSN summary, rakam shabdon me): Tally Sales voucher par Alt+P, ya bill ke print par "Tally format". e-Invoice ka QR / Ack No. abhi nahi.
> - **15 Dec, G2 (aadha):** Alt+M se party ko E-mail / WhatsApp ka message taiyaar khulta hai (Tally report, Sales voucher, Tax Invoice). File haath se jodni padti hai; apne aap bhejna nahi bana.
> - **15 Dec, e-Invoice:** portal ka IRN, Ack No. aur QR bill par chhapta hai (Tally Sales voucher par Ctrl+I se bharo). Software se IRN banana nahi bana (client se poochna baaki).
> - **GST me jaanchna baaki:** JSON portal par upload karke nahi dekha; 2B asli portal file se nahi jaancha; annual wala GSTR-9 ki file nahi hai.
> - **Adhura:** G3 (Sales Order dikhta hai; Delivery Note / Receipt Note Tally format me nahi).
> - **Baaki:** A7, B6, E1 - E3, F3, F4, G6, G7.

Nishan: ✅ hai · 🟡 adhura · ❌ nahi hai. "Hai" code padh kar likha hai, Ketanbhai se check karwana abhi baaki hai.

### A. Masters (ledger, group, party)

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| A1 | Tally ke saare groups | 🟡 | Lagbhag saare hain. **Branch / Divisions** group nahi hai |
| A2 | Group / ledger Create, Alter, Delete | 🟡 | Create, Alter hai. Delete ki jagah "Deactivate" |
| A3 | **Sundry Creditors / Debtors me ledger banana** (yani Tally se vendor / customer add karna) | ❌ | Abhi Tally in dono groups ko ledger banate waqt **chhupa deta hai**, aur party ledger read-only hai. Meeting me Ketanbhai isi par atke [00:06, 14:19] |
| A4 | Ledger me party ki poori detail: address, state, contact, mobile, PAN | ❌ | Tally ledger screen me sirf Name, Under, Opening balance, GSTIN. ERP vendor / customer master me ye fields hain |
| A5 | Ledger me bank detail (account, IFSC, branch) | 🟡 | ERP master me hai, Tally screen me nahi. Branch ka naam kahin nahi |
| A6 | Ledger me "Maintain balances bill-by-bill: Yes / No" | ❌ | Option nahi hai |
| A7 | GST number daalte hi naam, address, state apne aap | ❌ | Bahar ki paid service (GST API) chahiye |
| A8 | GSTIN / mobile duplicate check | ❌ | Abhi sirf format check hota hai |
| A9 | "Sundry Creditors for Expenses" (employees, kharche alag) | 🟡 | Sub-group khud bana sakte hain, pehle se bana nahi hai |

### B. Vouchers aur bill-to-bill

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| B1 | Contra, Payment, Receipt, Journal, Sales, Purchase, Credit / Debit note | ✅ | F4 - F9, Alt+F5, Alt+F6 |
| B2 | Bill ke against payment (set-off), aadha payment, bill-wise baaki report | 🟡 | Receipt / Payment me bill ke saamne lagta hai aur Receivables / Payables report hai. Tally jaisa New Ref / Advance / On Account aur uska format milana baaki |
| B3 | GST (CGST / SGST / IGST) apne aap | ✅ | Sales / Purchase voucher me apne aap |
| B4 | Duplicate voucher, Delete voucher | ✅ | Alt+2 aur Alt+D (Payment / Receipt / Journal / Contra). Sales / Purchase bill cancel hota hai |
| B5 | Stock Journal (10 kg me 9 kg maal, 1 kg waste ki entry) | 🟡 | Wastage ERP ke Production / Scrap me hai, Tally view me nahi dikhta |
| B6 | Payment screen se seedha NEFT | ❌ | Bank ke saath jodna padta hai. Aasaan raasta: bank me upload karne wali file |

### C. GST / Statutory (sabse zaroori)

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| C1 | GSTR-1: B2B, B2C, Credit / Debit note, **amendment bill** alag | ❌ | Koi GST report nahi |
| C2 | GSTR-1 me HSN Summary aur Document Summary (bill 52 se 102, cancel kitne) | ❌ | HSN code product par save hai, report nahi |
| C3 | GSTR-1 ki **JSON** (portal par upload) aur **Excel** (CA ke liye) | ❌ | |
| C4 | GSTR-3B apne aap bhare | ❌ | |
| C5 | GSTR-2B reconciliation: kis supplier ne credit di, kisne nahi | ❌ | Client chahta hai portal ID / password se seedha aaye. Seedha laane ke liye paid service (GSP) chahiye. Pehla raasta: portal se 2B file download karke yahan upload |
| C6 | Annual report (GST audit) | ❌ | |
| C7 | GST rate badle to "is tareekh se lagu" daal sakein | ❌ | Tax rate me tareekh nahi hai |

Ketanbhai ne saaf kaha: har mahine **sirf GSTR-1 aur GSTR-3B** bharte hain [65:08].

### D. Reports

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| D1 | Profit & Loss Tally format (Opening stock, Sales, Gross profit, Closing stock) | ✅ | Do taraf wala |
| D2 | Balance Sheet **detail me** (har party, bank, loan), ek key (F1) se khule, rang alag; stock band rahe | 🟡 | Balance Sheet hai, sab kholne wala button nahi |
| D3 | **Stock Summary** | ❌ | ERP me Stock page hai, Tally view me nahi |
| D4 | Stock Summary me F7 se cost, rate, Gross Profit, margin % | ❌ | ERP me Sales profit page hai |
| D5 | Ledger list naam se, kholte hi poora hisaab aur baaki rakam | 🟡 | Display > Ledger A-Z hai. D-A-L wala raasta aur ek screen me baaki rakam milana baaki |
| D6 | Saal badalna (Alt+F2), tareekh (F2) | 🟡 | F2 hai, Alt+F2 se saal nahi |
| D7 | FIFO (average rate nahi) | ✅ | Lot ke hisaab se |

### E. Tally jaisa chalna

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| E1 | Gateway of Tally | 🟡 | 16 Dec: asli Tally ke notes jaisa menu (7.1). Ratio Analysis 8.5 me banega |
| E2 | Saari shortcut keys | 🟡 | 16 Dec (7.3): notes wali list me se jinke peeche feature hai wo sab; Ctrl+F1 = poori list. Baaki: column keys, Ctrl+J / Ctrl+L, Ctrl+T (browser), Ctrl+Alt+B. Client ke laptop par jaanchna |
| E3 | Esc se peeche | 🟡 | 16 Dec: Gateway par "Quit ?", Tally se khule ERP page (PO, GRN, Dispatch) se Esc wapas. Client ke laptop par jaanchna |
| E4 | Ek saath kai tab | ✅ | Web hai |
| E5 | Accountant ko PO, Quotation, vendor, stock **Tally view me** (sirf dekhna) | 🟡 | Menu se ERP ke purane page khulte hain, Tally format me nahi |

### F. Login aur audit

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| F1 | Har department ka alag login | ✅ | |
| F2 | Password apne aap expire na ho | ✅ | |
| F3 | CA ke liye sirf-dekhne wala login, jab chahe band, tareekh par apne aap band | 🟡 | View-only role aur band karna ho sakta hai. Apne aap expire nahi |
| F4 | CA ko data de sakein jo unke Tally me khul jaye | ❌ | Tally ka backup folder hum nahi bana sakte. **XML export** bana sakte hain jo Tally me import hota hai. (9 Dec ko "XML abhi nahi" tay hua tha) |

### G. Meeting ki aur maangein (pehli list me chhoot gayi thi)

| # | Maang | Haal | Abhi kya hai / kya karna hai |
|---|---|---|---|
| G1 | **Print aur Excel**: Balance Sheet bank ko dene ke liye, baaki bill ki report party ko bhejne ke liye [15:57, 22:33] | ❌ | Tally view ki reports me print / export nahi hai |
| G2 | Voucher / report seedha **email** ("Open Mail") [04:10] | ❌ | |
| G3 | Delivery Note, Receipt Note, Sales Order Tally view me dikhein [04:10] | 🟡 | ERP me Dispatch, GRN, Quotation ke naam se hain |
| G4 | Bechte waqt dikhe ki **pichhli baar kis rate / margin par diya tha** [29:48] | 🟡 | Quotation me product ka pichhla rate aata hai. Party-wise aur margin ke saath nahi, Sales voucher me nahi |
| G5 | HSN code se GST rate apne aap [34:01] | 🟡 | Product par HSN aur tax rate haath se chunte hain |
| G6 | Accountant entries check karke "verify" mark kare [60:30] | ❌ | |
| G7 | Branch ko diya paisa, wapas aaya, baaki ka hisaab [10:35] | ❌ | |
| G8 | GST niyam badle to software update milta rahe [06:50, 34:53] | — | Ye banane ki cheez nahi, hamari saal bhar ki zimmedari. Kharcha client se tay karna |
| G9 | (Aage ke liye) Purchase me AI: vendor ka performance, sabse kam rate, quotation mangwana [56:34] | — | Client ne vichaar bataya, abhi ki maang nahi |

### H. Tally me hota hai, par meeting me baat nahi hui

Client ne "0.1% bhi farak nahi" kaha hai [59:51], isliye **ye list poori nahi hai**. Laptop wale Tally ki har screen khol kar dekhna hai ki unke yahan kya-kya istemal hota hai:

Bank reconciliation · e-Invoice · e-Way Bill · TDS / TCS · Cost centre · Cheque printing · Bill ka print format · Stock group / Godown · Price list · Byaaj (interest) ka hisaab · Budget · Cash flow aur Ratio analysis · Payroll · F11 / F12 ki settings · Ek se zyada company · Data import

---

## 4. Banane ka sujhaya kram

**Ye sirf shuruaat ka kram hai, poora kaam nahi.** Upar ke G aur H wale points aur laptop se milne wali cheezein isme judti jayengi.

| Step | Kya | Kyun pehle |
|---|---|---|
| 1 | **Party master Tally se** (A3, A4, A5, A6, A8, A1, A9) | Client ka sabse zor, aur baaki sab (bill-wise, GST) isi detail par tika hai |
| 2 | **GSTR-1** (C1, C2, C3) | Har mahine bharna hota hai |
| 3 | **GSTR-3B + 2B reconciliation (file upload se)** (C4, C5, C7) | Taxation ka doosra hissa |
| 4 | **Bill-to-bill poora + Balance Sheet detail + saal badalna** (B2, D2, D5, D6) | Roz ka kaam |
| 5 | **Stock Summary + margin + PO / Quotation view** (D3, D4, E5, B5) | |
| 6 | **Shortcut keys + Gateway milana** (E1, E2, E3, B4) | Asli Tally aur shortcut ki photo se |
| 7 | CA login expiry, annual report, XML export (F3, F4, C6) | |

Asli Tally (laptop) har step shuru karne se pehle dekhna hai, taaki screen bilkul waisi bane.

---

## 4B. Asli Tally dekhne ke baad (11 Dec)

Poori screen-by-screen detail: `tally_study_notes.md`. Har step banate waqt wahi se milana hai.

- **Abhi nahi banana** (unke Tally me band / istemal nahi): TDS / TCS, Cost centre, Byaaj, Price list, Payroll, Budget, Cheque printing.
- **Naya juda:** Go To (Alt+G) har screen se; Duplicate (Alt+2), Cancel (Alt+X), Delete (Alt+D) teeno alag; WhatsApp / Email share; Cheque Register; kai Sales voucher type alag numbering ke saath; rate-wise GST ledger; ~1000 ledger ke liye tez search.
- **Client se pakka karna:** GST return abhi kahan se banta hai (is Tally me company GSTIN nahi hai), aur ek mahine ka bhara hua GSTR-1 (JSON + Excel) aur 3B; purane ~1000 ledger laane hain ya nahi; bank reconciliation chahiye ya nahi.

## 5. Client se poochne / paane wali cheezein

1. **Ketanbhai se:** shortcut keys wale keyboard ki photo aur Tally ke groups ki photo (meeting me bhejne ko kaha tha, Pradeep bhai ke through) [04:44, 05:10].
2. **Vendor add:** ERP master ka "Add Vendor" button band karein, ya dono jagah se add ho? Pradeep bhai ne band karne ko kaha, hamne dono ka sujhav diya tha. Meri salah: **dono jagah se, ek hi list**, kyunki Purchase wale ke paas Tally nahi hoga.
3. **GSTIN se auto-detail aur 2B seedha portal se:** dono ke liye paid service lagti hai. Kharcha client dega?
4. **Direct NEFT:** abhi chahiye, ya bank ki file kaafi hai?
5. Unka Tally purana version hai, naya (7.x) update nahi hua. Client ne kaha zaroorat ho to latest le denge [28:30 - 29:19].

## 6. Hamne meeting me jo kaha tha (yaad rahe)

- Net ke bina nahi chalega (web hai) [05:44]
- Groups / ledgers aap khud edit kar sakoge [10:12]
- Kai tab khul jayenge [06:23]
- Duplicate vendor check ho jayega [50:17]
- URL aur ID password bhej denge, Pradeep bhai apne laptop par aur Ketanbhai bhi test karenge [63:38 - 64:27, 67:35]

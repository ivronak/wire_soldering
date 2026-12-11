# Asli TallyPrime ke notes (client ka laptop)

Laptop wali Claude session "Tally client requirements review" se aate hain. Shuru: 11 Dec 2026. Edition: **TallyPrime Silver**, purani release ("Upgrade to Latest Release" button dikhta hai; version number abhi nahi dekha).

> **Jay Gurudev client ki apni company hai** (Hardik ne confirm kiya, 11 Dec). Iske voucher types (Tractor Logs Purchase, Peeling, Dryer, Press Production) se ye plywood jaisi factory lagti hai, wire soldering nahi. Isliye Tally ka **dhaancha aur chalne ka tareeka** yahan se lena hai; iske apne production voucher wire ERP me copy nahi karne (jab tak client na kahe). **Faisla (Hardik, 11 Dec):** software abhi sirf hamare wire ERP ke liye chahiye. Ek se zyada company nahi banani.

## 1. Gateway of Tally

**Upar ki patti:** search "Find details entered in masters and transactions (Alt+F)". Menu: K: Company, Y: Data, Z: Exchange, G: Go To, O: Import, E: Export, M: Share, P: Print, F1: Help.

**Baaya hissa:** Current Period, Current Date (din + tareekh), Name of Company, Date of Last Entry.

**Menu box** (bracket me hotkey):

| Heading | Items |
|---|---|
| MASTERS | Create (C), Alter (A), CHart of Accounts (H) |
| TRANSACTIONS | Vouchers (V), Day BooK (K) |
| UTILITIES | BaNking (N), Bharat ConnEct (E) |
| REPORTS | Balance Sheet (B), Profit & Loss A/c (P), Stock Summary (S), Ratio Analysis (R) |
| (neeche) | Display More Reports (D), DashbOard (O), Quit (Q) |

**Daaye buttons:** F2: Date, F3: Company, U: Upgrade.
**Rang:** upar gehra neela, menu box halka neela, chuna hua item peela, hotkey akshar neela.

### Hamare Gateway se farak (`app/tally/routes.py`)

- Upar ki patti (Company, Data, Exchange, Go To, Import, Export, Share, Print, Help) aur Alt+F search nahi hai (sirf Alt+G).
- Utilities (Banking, Bharat Connect), Stock Summary, Ratio Analysis, Display More Reports, Dashboard nahi hain.
- Hamare yahan extra hain: Display, poora "Sales and Purchase" section, Trial Balance / Cash Bank Book / Receivables / Payables seedha menu me (asli Tally me ye andar hote honge, Display More Reports dekhne par pata chalega).
- Baaye hisse me "Date of Last Entry" nahi hai. Daaye F3: Company nahi hai.

## 2. Version aur F11 features (hissa 1)

**TallyPrime Release 7.0, Silver.** (Company: Jay Gurudev)

| Unke yahan CHALU | Unke yahan BAND |
|---|---|
| Maintain Accounts | Cost Centres |
| **Bill-wise entry** | Interest calculation |
| **Maintain Inventory** | Price Levels |
| Integrate Accounts with Inventory | Batches |
| **GST** | Job Order / Costing |
| Browser Access for Reports | Discount column, Actual + Billed qty |
| | TDS, TCS, VAT, Excise, Service Tax |
| | Payroll, Tally.NET, multiple addresses, Mark modified vouchers |

Matlab requirements ke "H" wale points me se TDS / TCS, Cost centre, Byaaj, Price list, Payroll **abhi banane ki zaroorat nahi** (client se ek baar pakka karna).

## 3. Menu tree

**Create > List of Masters**
- Accounting: Group, Ledger, Currency, Budget, Scenario, Voucher Type, Credit Limits
- Inventory: Stock Group, Stock Category, Stock Item, Unit, Godown
- Statutory: GST Registration, GST Classification, Company GST Details, PAN/CIN Details

**Display More Reports:** Trial Balance (T), Day Book (D), Cash Flow (C), Funds Flow (F), Account Books (A), Statements of Accounts (S), Inventory Books (I), StatEments of Inventory (E), StatutOry Reports (O), EXception Reports (X), Analysis & Verification (V)

| Sub-menu | Andar kya hai |
|---|---|
| Account Books | Cash/Bank Book(s), Ledger, Group Summary, Group Vouchers, Registers (Contra, Payment, Receipt, Sales, Purchase, Journal, Debit Note, Credit Note), Voucher Clarification |
| Statements of Accounts | Outstandings, Statistics |
| Inventory Books | Stock Item, Godowns, Stock Group Summary, Stock Category Summary, Stock Transfer Journal Register, Physical Stock Register |
| Statements of Inventory | Stock Query, Movement Analysis, Ageing Analysis, Cost Estimation |
| Exception Reports | Memorandum / Optional / Cancelled / Post-Dated Vouchers, Negative Ledgers, Negative Stock, Overdue Receivables, Overdue Payables |
| Analysis & Verification | Data Analysis, Voucher Verification |
| Statutory > GST Reports | Track GST Return Activities, GSTR-1, GSTR-3B, Annual Computation, e-Way Bill, GSTR-1/2A/2B Reconciliation, Challan Reconciliation, IMS, GST Utilities, Other Reports |
| Statutory (aur) | MSME Reports |

**Banking:** Banking Activities, Imported Bank Data, Cheque Printing, Cheque Register, Post-dated Summary, Deposit Slip, Payment Advice

## 4. Chalne ka tareeka aur look

- Menu me har item ka ek hotkey akshar. Esc = ek level peeche.
- Form me pehla Esc = field khaali, doosra Esc = "Quit? Yes or No".
- Upar gehra neela bar, title patti halki neeli, menu box halka neela, chuna hua peela, daayi taraf F-key buttons ka column, neeche action bar.

## 5. Ledger creation (hissa 2, test ledger banakar dekha) — A3 se A8

**Layout:** upar Name + (alias); upar daayein "Total Opening Balance" (Dr, Cr, Difference). Baayein: Under + group ke hisaab se fields. Daayein: Mailing Details, Banking Details, Tax Registration Details. Neeche: Opening Balance (on books-begin date).

**Sundry Creditors / Debtors me fields ka kram:**

| # | Field | Options / note |
|---|---|---|
| 1 | Name, (alias) | |
| 2 | Under | Group list me search, list ke upar "Create". Pichhla chuna group yaad rehta hai; neeche parent group italic me |
| 3 | Maintain balances bill-by-bill (Y/N) | Yes par: Default credit period, Check for credit days during voucher entry |
| 4 | Mailing Name | Name se apne aap |
| 5 | Address | Kai line |
| 6 | State | List, default = company ka state |
| 7 | Country, Pincode | Default India |
| 8 | Provide bank details (Y/N) | Yes par popup, kai rows. Transaction Type: ATM, Card, Cheque, ECS, e-Fund Transfer, Electronic Cheque, Electronic DD/PO, UPI, Others, End of List. e-Fund Transfer me: A/c No, IFS Code, Bank Name (branch field nahi) |
| 9 | PAN / IT No | |
| 10 | Registration type | Unknown, Composition, Regular (default), Unregistered/Consumer |
| 11 | GSTIN / UIN | |
| 12 | Set/Alter additional GST details (Y/N) | Popup: Place of Supply, Is the Party a Transporter |
| 13 | Opening Balance | |

Aakhir me "Accept? Yes or No", save ke baad **nayi khaali creation screen**.

**Buttons:** F10 Other Masters, I More Details, L "Fetch Details Using GSTIN/UIN", F12 Configure, A Accept. Alter me D Delete (Alt+D, phir "Delete? Yes or No").

**More Details (I):** Name & Alias, Description, Notes, Bill-wise, Inventory values affected, Credit Limit, Opening balance, MSME, Mailing, Contact Details, Multiple Mobile Nos, Default WhatsApp No, Party Bank, GST Registration (+ history).

**Contact Details:** Contact name, Phone, Primary Mobile (+91), Fax, E-mail, CC to, Website. (Unke F12 me Contact Details = No.)

**Keys:** Enter = aage, Backspace (bina badle field par) = peeche, Esc = field khaali, dobara Esc = "Quit? Yes or No".

**Duplicate:** naam same ho to "Oops! Name already exists. Enter a different name." (Client GSTIN / mobile se bhi check chahta hai, wo hamein extra banana hai.)

**Unke data me lagbhag 1000 ledger hain.**

## 6. Groups — A1, A9

- CHart of Accounts > Groups: tree view. **49 groups** = Tally ke 28 standard (Branch / Divisions samet) + 21 unke apne sub-groups.
- Unke sub-groups: Sundry Creditors ke andar 8 (kharid ke prakaar se), Sundry Debtors ke andar 2, Indirect Expenses ke andar 10 (diesel, electrical, labour, machinery item, marketing, office, salary, supervisor, transportation, building material), Indirect Incomes ke andar 1 (scrap).
- Chart screen ke buttons: Enter = Alter, Space = Select, Alt+C = Create, D = Delete, Multi-Masters.
- **Group Creation fields:** Name, alias, Under (default Primary), Nature of Group (jab Primary ho), behaves like sub-ledger, Nett Dr/Cr balances, Used for calculation, Method to allocate in purchase invoice, HSN/SAC details, GST Rate details.

## 7. Vouchers (hissa 3, test entry daal / badal / cancel / delete karke dekha; test voucher hata diye) — B1 se B6

### Unke yahan ke voucher types

| Type | Key | Lagbhag kitne |
|---|---|---|
| Payment | F5 | 4000 (sabse zyada) |
| Receipt | F6 | 750 |
| **Press Production** (unka apna) | Alt+F7 | 500 |
| Purchase (+ "Tractor Logs Purchase" F9 popup me) | F9 | 250 |
| Contra | F4 | 80 |
| Journal | F7 | 28 |
| Sales ke 5 type: Bill Sales, Cash Sales, GST Sales, Local Sales, Sales | F8 popup | |
| Dryer Production, Pelling Production (unke apne), Stock Journal, Physical Stock | | |
| Credit Note (Alt+F6), Debit Note (Alt+F5) | | kabhi use nahi |

Delivery Note, Receipt Note, Sales Order, Purchase Order **active nahi** hain.

### Voucher screen (sab me common)

Upar baayein type ka badge + No., daayein date + din; har type ka halka alag rang. Daayein: F2-F10, Autofill, Change Mode, More Details, Optional, Post-Dated. Neeche: Accept / Delete / Cancel Vch. Ctrl+A save; Alt+C se list ke andar hi naya master; Narration ke baad "Accept? Yes or No", phir agla khaali voucher.

### Har type ka kram

- **Payment / Receipt:** Account (cash/bank) + Current balance → Particulars | Amount → party ke neeche Cur Bal → bill-wise → Narration.
- **Journal / Credit Note / Debit Note:** By / To lines, Debit / Credit.
- **Purchase:** Supplier Invoice No + Date → Party → Purchase ledger → items.
- **Sales:** Party → popup **Dispatch Details** (Delivery Note no, Dispatch Doc, through, Destination, Carrier, LR-RR no + date, Vehicle) → popup **Party Details** (Buyer, Mailing name, Address, State, Country, GST reg type, GSTIN, Place of Supply) → Sales ledger → Item | Qty | Rate | per | Amount (item list me stock balance dikhta hai) → popup **Item Allocations** (Godown, Qty, Rate, per, Amount; unke yahan godown = sheet size) → khaali item par Enter → ledger lines: **GST ledger haath se chunte hain**, rate + amount apne aap (unke ledger rate-wise alag: Input/Output CGST/SGST 2.5, 6, 9, 14%) → total par Enter → Bill-wise.
- **Stock Journal / Press Production:** baayein Source (Consumption), daayein Destination (Production): Item, Godown, Qty, Rate, Amount.

### Bill-wise popup

Title "Bill-wise Details for <party>, Up to ₹x Dr". Columns: Type of Ref (Advance, Agst Ref, New Ref, On Account) | Name | Due date / Credit days | Amount | Dr/Cr.
- Sales me default **New Ref** (name = bill no).
- Receipt me default **Agst Ref** → Pending Bills popup (Name, Bill Date, Due Date, Balance, Final Balance). Aadha payment ho to baaki bacha rehta hai.

## 8. Day Book aur reports

- **Day Book:** Date, Particulars, Vch Type, Vch No, Debit/Inwards, Credit/Outwards. Enter = alter, Space = select, Alt+A add, **Alt+2 duplicate** (bhara hua, naya number), Alt+I insert, **Alt+D delete** (poochta hai, phir poora gayab), **Alt+X cancel** ("(cancelled)" dikhta hai, number bana rehta hai, ledger se hat jaata hai).
- **Ledger report:** Date, Particulars, Vch Type, No, Debit, Credit; Opening / Current Total / Closing. F5 Bill-wise, F6 Monthly.
- **Ledger Outstandings:** Date, Ref No, Opening Amt, Pending Amt, Due on, Overdue days.

## 9. Print, Export, Share — G1, G2

- **Print (Alt+P):** Title / Printer / Paper / Copies → Configure / Preview / Print.
- **Tax Invoice layout:** baayein company + Consignee + Buyer ke dabbe; daayein grid (Invoice No, Dated, Delivery Note, Terms of Payment, Ref, Buyer's Order No, Dispatch Doc, Dispatched through, Destination, Terms of Delivery); table Sl, Description, HSN/SAC, Qty, Rate, per, Amount; GST lines italic; rakam shabdon me; HSN tax summary (Taxable, CGST rate/amt, SGST rate/amt, total tax); tax shabdon me; Declaration; Authorised Signatory; "This is a Computer Generated Invoice".
- **Export (Alt+E):** Current / Others / GST Returns / Masters / Transactions. Formats: CSV, Excel, HTML, JPEG, JSON, PDF, XML.
- **Share (Alt+M):** E-mail (Ctrl+M), WhatsApp.

## 10. GST (hissa 4) — C1 se C7

**Dhyan:**
- Is Tally company me **GSTIN dala hi nahi gaya**: GSTR-1 me "Included" khaali, saare outward voucher "Uncertain" ("GST Registration Details of the Company are invalid or not specified"), 2B import par "GSTIN/UIN is not provided". Dekhe gaye stock item me HSN bhi nahi. Yani bhara hua GSTR-1 is Tally se dekhne ko nahi mila; asli filed file (JSON / Excel) client se mangni chahiye.
- Dekhe gaye stock item ka Costing Method **Avg. Cost** tha. Meeting me Ketanbhai ne yahi kaha tha ki Tally average karta hai aur unhe **FIFO** chahiye [40:36]; hamara ERP FIFO hai, to badalna nahi.

### GSTR-1

**Header:** GST Registration, Status, ARN, ARN Date, period (mahina). Upar voucher count: Total → Included / Not Relevant / Uncertain (corrections needed).

**"Return View" columns:** Vch Count, Taxable, IGST, CGST, SGST/UTGST, Cess, Tax Amt, Invoice Amt. Har row Enter se drill-down.

| Rows (table number) |
|---|
| B2B (4A, 4B, 4C, 6B, 6C) |
| B2C Large (5A, 5B) |
| Exports (6A) |
| Credit/Debit Note Registered (9B), Unregistered (9B) |
| Amended B2B (9A), Amended B2C Large (9A), Amended Exports (9A) |
| Amended CDN Registered (9C), Unregistered (9C) |
| B2C Small (7) |
| Nil Rated (8A-8D) |
| Amendment B2C Small (10) |
| Tax Liability on Advances 11A(1), 11A(2) |
| Adjustment of Advances 11B(1), 11B(2) |
| Amended Advances Liability (11A), Amendment of Adjusted Advances (11B) |
| HSN Summary (12) |
| Document Summary (13) |

**Buttons:** Period, Nature View, Validate Party GSTIN, Mark as Filed, Exception Reports, Open GST Portal, Update ARN.

- **HSN Summary columns:** HSN/SAC, Description, UQC, Qty, Total Amt, Tax Rate, Taxable, IGST, CGST, SGST, Cess, Tax Amt.
- **Document Summary columns:** Nature of Document, Vch No From, To, Voucher Count, Cancelled, Nett Issued.
- **Export:** "Upload GSTR-1" me pending vouchers ki list → Export (Offline) ya Send (Online).

### GSTR-3B

Wahi header. Columns: Taxable, IGST, CGST, SGST, Cess, Tax.
Rows: 3.1 Outward + reverse charge inward; 3.2 Interstate; 4 ITC (A Available, B Reversed, C Net = A - B, D Other: reclaimed ITC, ineligible 16(4)/PoS); 5 Exempt / Nil / Non-GST inward; 6.1 Interest, Late fee, Penalty.

### GSTR-2B Reconciliation

Status: Reconciled / Unreconciled / Uncertain. Books vs Portal. Columns: count, taxable, IGST, CGST, SGST, Cess, tax, invoice amt, Status.
Rows: ITC Available Part A (registered persons, ISD, reverse charge, import of goods), Part B reversal, Total Available; phir ITC Unavailable isi tarah.
**File lana:** Import → GST Returns → GST Registration, Return Type GSTR-2B, File Path, File. (Yani portal se file download karke upload, jaisa humne pehla raasta socha tha.)

### Annual Computation

Liability (taxable outward + inward, non-taxable outward, missing invoices) → ITC (ITC, reversal) → Interest / late fee → HSN summary outward / inward.

### Stock item par GST

GST applicability, HSN/SAC details (company/group se ya yahin), GST Rate details, Taxability, Rate %, Type of Supply. **Rate history table:** Applicable From, Rate Details, Classification, Slab rate, Taxability, Reverse Charge, Eligible ITC. (C7)

## 11. Reports (hissa 5) — D1 se D6

### Har report me common

F2 = period; **Alt+F2** = "Change Period" box (From / To); **Alt+F1** = detail view (group ke andar ledger); Enter = andar jao (drill-down); Esc = peeche.
Daayein buttons: Basis of Values, Change View, Exception Reports, Save View, Apply Filter, New/Alter/Delete/Auto Column, Configure. Neeche: Select, Remove Line, Restore Line.
Rakam Indian comma format me; ulta balance "(-)" ke saath.

### Balance Sheet

Liabilities | Assets, dono ka Total. Group ka side uske balance ke sign se badal jaata hai. P&L A/c ke neeche Opening Balance + Current Period. "Difference in opening balances" ki line. F8 Valuation. Enter → Group Summary (Closing Debit / Credit; Group-wise, Ledger-wise, Monthly).

### Profit & Loss

Baayein: Opening Stock, Purchase, Direct Expenses, Gross Profit c/o, phir Indirect Incomes / Expenses, Nett Profit. Daayein: Sales, Closing Stock, Gross Profit b/f.

### Trial Balance

Particulars | Closing Debit, Credit; Grand Total.

### Stock Summary

Columns: Closing Qty, Rate, Value. Pehle stock group, phir bina group wale item. F4 = group, F5 = item-wise, F6 = monthly, **F7 = Show Profit** → Outwards Qty, Rate, Value, Consumption, Gross Profit, Perc % + Closing.
Drill: Group Summary → Item Monthly Summary (Inwards, Outwards, Closing; April-March; graph).
(Is data me consumption zyadatar khaali hai, isliye GP 100% dikhta hai.)

### Cash / Bank Book

Groups Cash-in-Hand, Bank Accounts, Bank OD, andar ledgers; Closing Dr / Cr. Ledger → Monthly Summary (Debit, Credit, Closing Balance, bar graph).

### Bills Receivable / Payable

Date, Ref No, Party, Pending Amt, Due on, Overdue days. Buttons: Group, Payable / Receivable toggle, Ageing Method, Ledger-wise.

### Go To (Alt+G)

Kisi bhi screen se: report ki list + Create / Alter master, Create voucher.

### Report export (Alt+E → Current)

Report ke show options + File Format, Export to, Folder, File Name → Configure / Export.

## 12. Client asal me kya use karta hai (hissa 6, aakhri)

| Haan | Nahi | Lagta hai nahi |
|---|---|---|
| Bill-wise | Cheque printing (bank set nahi) | Bank reconciliation (saari entry unreconciled) |
| Stock / inventory | TDS / TCS, Cost centre, Interest, Price list, Payroll (F11 me band) | GST return / e-Invoice / e-Way (company ka GSTIN hi nahi) |
| Cheque ki entry (Cheque Register bhara hai) | Budget (list khaali) | |

Data import: pata nahi.

**Bank reconciliation screen (agar banani ho):** bank list (only in books / only in bank) → Summary (balance as per books, unreconciled withdrawals / deposits, expected bank balance) → Manual (Date, Particulars, Instrument No, Instrument Date, Bank Date, Deposit, Withdrawal).

## 14. Shortcut keys (client ke mouse pad ki photo, 11 Dec)

| General | Kaam |
|---|---|
| Esc | Pichhli screen |
| F10 | Saare voucher type ki list |
| Alt+C | Entry ke andar naya master |
| Alt+D | Voucher delete |
| Alt+M | E-mail menu |
| Alt+R | Pichhli ledger entry se narration lao |
| Alt+X | Voucher cancel |
| Ctrl+F | AutoFilter details |
| Ctrl+F1 | Chune hue button ki help |
| Ctrl+H | Change mode |
| Ctrl+T | Post-dated mark karo |
| Ctrl+Alt+B | Version dekho |

| Reports | Kaam |
|---|---|
| Alt+2 | Entry duplicate karke nayi banao |
| Alt+A | Column alter |
| Alt+C | Naya column jodo |
| Alt+D | Column delete |
| Alt+I | Report me voucher insert |
| Alt+N | Column apne aap repeat |
| Alt+U | Chhupayi line wapas |
| Ctrl+F | Report filter |
| Ctrl+J | Exceptions dekho |
| Ctrl+L | View save |
| Ctrl+R | Line chhupao |
| Space | Line select / hatao |

| Nayi entry | Voucher |
|---|---|
| F4 / F5 / F6 / F7 / F8 / F9 | Contra / Payment / Receipt / Journal / Sales Invoice / Purchase |
| Ctrl+F9 / Ctrl+F8 | Purchase Order / Sales Order (Quotation) |
| Alt+2 | Duplicate voucher |
| Alt+F5 / Alt+F6 / Alt+F7 | Debit Note / Credit Note / Stock Journal |
| Alt+F8 / Alt+F9 | Delivery Note / Receipt Note |

**Browser ki seema:** Ctrl+T browser khud le leta hai (naya tab), web app use rok nahi sakta. Post-dated ke liye doosri key deni hogi. Baaki keys banate waqt ek-ek karke browser me jaanchni hain.

## 15. Tax Invoice ka asli print (client ka diya PDF, 11 Dec) — e-Invoice wala

PDF me asli party ka data hai, isliye yahan sirf dhaancha. Ye **service** ka bill hai (Qty / Rate ke column nahi).

1. **Sabse upar:** beech me "Tax Invoice"; daayein "e-Invoice" + bada **QR code**.
2. Uske neeche baayein: **IRN**, **Ack No.**, **Ack Date**.
3. **Baayan dabba:** apni company (naam bold, address, GSTIN/UIN, State Name + Code, E-Mail); uske neeche **Buyer (Bill to)** (naam bold, address, GSTIN/UIN, State Name + Code).
4. **Daayan grid:** Invoice No. | Dated; (khaali) | Mode/Terms of Payment; Reference No. & Date | Other References; Terms of Delivery.
5. **Table:** Sl No. | Particulars | HSN/SAC | Amount. Item naam bold, uske neeche vivran italic. CGST, SGST daayein sate hue bold; Round Off alag line.
6. **Total** (rupee chinh ke saath), phir "Amount Chargeable (in words)" aur daayein "E. & O.E".
7. **HSN summary:** HSN/SAC | Taxable Value | CGST (Rate, Amount) | SGST/UTGST (Rate, Amount) | Total Tax Amount; neeche Total line.
8. "Tax Amount (in words)", phir daayein "for <company>" + "Authorised Signatory".
9. Sabse neeche beech me "This is a Computer Generated Invoice".

Rakam Indian comma me (49,33,248.00), tareekh "7-Nov-26" jaisi.

**Client se poochna:** IRN aur QR sarkari e-Invoice portal se aate hain. Wo portal par haath se banakar number daalenge, ya software khud banaye (uske liye paid GSP / API lagti hai)?

## 13. Maang ki list me jo nahi tha

- Unke apne production voucher type (wire ERP me nahi chahiye)
- Kai Sales voucher type, har ek ki alag numbering
- Rate-wise alag GST ledger
- Godown field me sheet ka size likhte hain
- ~1000 ledger, yani search tez honi chahiye
- WhatsApp share
- Go To (Alt+G)
- Duplicate, Cancel, Delete teeno alag
- Cheque Register
- Report me New / Auto Column aur Save View
- GST IMS menu
- Unki books me "Difference in opening balances" hai (data laaye to ye saath aayega)

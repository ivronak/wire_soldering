# T0 — Asli Tally ke screens jo chahiye (accountant / client se, 9 Dec 2026)

Maksad: hum **asli Tally dekh ke** mockup banayenge, web research se nahi. Har screen ke **screenshot** (poori screen, F12 / Configure ke options bhi jahan ho) aur kuch sawal. Version batao: TallyPrime ya Tally.ERP 9, release number (jaise 5.0 / 6.0).

Screenshots ek folder me daalo (jaise `mockups/tally_screens/`), file ka naam screen ka naam.

## A. Gateway aur shell
1. Gateway of Tally (poora menu, jo options dikhte hain: Masters, Vouchers, Reports...). Top bar aur right-side buttons (F1... shortcuts) bhi.
2. Company select / company info, financial year (kaunsa saal, kab shuru).
3. Koi bhi report me **F2 (period)**, **F12 (Configure)** ka box.

## B. Masters
4. Ledger creation screen (Group, Opening balance, bill-wise on/off, GST details, Cr/Dr).
5. Ledger alteration / list (Chart of Accounts list).
6. Group creation + Groups ki list.
7. Voucher Types ki list (kaunse default, kaunse custom bane hain).
8. Stock Item, Stock Group, Unit, Godown (agar Tally me inventory chalta hai to).

## C. Voucher entry (sabse zaroori)
9. **Payment (F5), Receipt (F6), Contra (F4), Journal (F7)** — har ek ka entry screen, ek bhari hui entry ke saath (single-entry aur double-entry mode agar dono use hote hain).
10. **Sales (F8)** aur **Purchase (F9)** — **invoice mode** (item-wise) aur voucher mode, jo client use karta hai. GST aur charges kaise dikhte hain.
11. **Credit Note, Debit Note.**
12. **Delivery Note, Receipt Note, Sales Order, Purchase Order** (agar use hote hain).
13. Bill-wise: **New Ref / Agst Ref / On Account / Advance** ka box.
14. Voucher **Alter** (edit) aur **Cancel / Delete** kaise hota hai, aur **edit log** (agar on hai).
15. Voucher numbering: kaise chalta hai (har type ka alag, saal ke hisaab se?), ek example number.

## D. Reports
16. **Day Book** (list + F-key se type filter).
17. **Trial Balance.**
18. **Profit & Loss A/c** — horizontal (do taraf) aur dono Trading ke saath/bina.
19. **Balance Sheet.**
20. **Outstandings:** Receivables aur Payables (Bills ageing).
21. **Ledger Vouchers / Ledger statement**, **Group Summary**.
22. **Cash / Bank Book.**
23. **Stock Summary** (agar inventory ho).
24. **GST reports:** GSTR-1, GSTR-3B summary (abhi sirf dekhne ke liye).

## E. Accountant se pooch ke batao (haan / nahi / kaise)
- Kaunse voucher types roz use hote hain (Payment, Receipt, Contra, Journal, Sales, Purchase, Credit / Debit note)?
- Sales voucher **item invoice** me banate ho ya sirf amount (accounting voucher)?
- Delivery Note use hota hai? Invoice kab banate ho (maal se pehle / baad / saath)?
- Bill-wise (Agst Ref) hamesha on?
- Voucher me galti hone par Alter karte ho ya Cancel + naya?
- Cost centre / bank reconciliation / TDS use hota hai?
- Closing stock Tally me kaise aata hai (manual ya stock item se)?
- Koi custom report ya shortcut jo roz chahiye?
- Tally se data import / export chahiye (XML) — abhi ya baad me?

## Iske baad
Screenshots milte hi main har screen ka **HTML mockup** banaunga (Tally jaisa look, keyboard flow ke saath). Aap / accountant approve karoge, uske baad hi T1 (engine) shuru hoga.

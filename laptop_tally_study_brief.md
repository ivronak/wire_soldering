# Laptop wale Claude ke liye: client ke TallyPrime ko padhna

## Tum kaun ho, kaam kya hai

Hum ek web ERP bana rahe hain (Flask) jisme ek Tally jaisa accounting module hai. Client chahta hai ki wo **bilkul asli Tally jaisa** ho, taaki Tally jaanne wala accountant pehle din se kaam kar sake.

Is laptop par client ka TallyPrime chal raha hai. **Tumhara kaam: usko ek-ek screen khol kar dekhna aur bareek notes likhna.** Code nahi likhna. Code doosri session me banega, wahan tumhare notes hi uski aankhein honge. Isliye jo screen par dikhe wahi likho, andaza nahi.

Saath me `tally_client_requirements_2026_12_10.md` hai: client ki maangon ki list. Pehle use padh lo.

User (Hardik) developer nahi hai. Usse simple Hinglish me baat karo.

## Shuru karne se pehle

1. Computer use se TallyPrime ka access maango.
2. **Backup lo:** Tally ke andar jo Backup ka option hai usse company data ka backup. Backup bane bina kuch mat badlo.
3. Entry karke dekhni ho to **nayi test company** banao (naam `ERP Study`) aur sirf usme karo. Client ne izaazat di hai, phir bhi unki asli company me add / edit / delete mat karo; usme sirf dekho.
4. Ye mat karna: GST portal / bank / email par kuch bhejna, koi password daalna, license / activation / Tally update chhedna. Aisi zaroorat ho to user se kaho.

## Notes me client ka asli data mat likhna

Party ke naam, GSTIN, bank number, rakam notes me nahi chahiye. Sirf **screen ka dhaancha**: field ke naam, kram, options, buttons.

## Har screen ke liye kya likhna hai

- Wahan tak kaise pahunche (menu ka raasta + shortcut key)
- Screen ka title
- Saare fields **usi kram me**, har field ke options aur default value
- Daayi taraf aur neeche ke buttons, unki keys
- Enter, Esc, Backspace, F2, F12 dabane par kya hota hai
- Report ho to columns, drill-down (Enter par kahan jaata hai), Alt+F1 / detail view me kya badalta hai
- Konsa option Yes karne par naye fields khulte hain

## Kis kram me dekhna hai

1. **Gateway of Tally**: poora menu tree, har sub-menu. Saath me Tally ka version aur F11 ki on features.
2. **Ledger creation**, khaas kar `Sundry Debtors` aur `Sundry Creditors` me: address, state, mobile, GSTIN, bank detail, **Maintain balances bill-by-bill** aur baaki sab. Alter aur Display bhi.
3. **Groups** ki poori list aur Group creation.
4. **Vouchers**: Contra, Payment, Receipt, Journal, Sales, Purchase, Credit Note, Debit Note, Stock Journal, Delivery Note, Receipt Note. Sales invoice me GST kaise lagta hai, bill-wise popup (New Ref / Agst Ref / Advance / On Account), Duplicate / Cancel / Delete voucher.
5. **GST** (sabse zaroori): GSTR-1 ke saare hisse (B2B, B2C, Credit / Debit Note, amendment, HSN Summary, Document Summary), GSTR-3B, GSTR-2B reconciliation, JSON aur Excel export ke options, GST rate "applicable from" tareekh ke saath kaise badalta hai.
6. **Reports**: Balance Sheet (normal aur detail), Profit & Loss, Trial Balance, Day Book, Stock Summary (aur usme margin / gross profit kaise dikhta hai), Receivables / Payables bill-wise, Cash / Bank Book, Ledger, period badalna (F2, Alt+F2).
7. **Print, Export, Email**: kaunse formats aate hain, Sales invoice ka print kaisa dikhta hai.
8. **Baaki menu**: bank reconciliation, e-Invoice, e-Way Bill, TDS / TCS, cost centre, cheque printing, price list, interest, budget, payroll, data import. Har ek ke liye likho ki **unki asli company me ye istemal ho raha hai ya nahi**.

## Notes kahan likhne hain

Isi folder me `tally_study_notes.md` banao. **Har hissa dekhte hi file me likh do**, aakhir ke liye mat chhodo. Requirements list ke jis point se screen judi ho uska number (jaise A3, C1) saath me likho. List me jo cheez nahi thi par Tally me mili, use alag heading "List me nahi tha" me daalo.

Kaam khatam ho to user se kaho ki `tally_study_notes.md` wapas purani session me bhej de.

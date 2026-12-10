# Tally-style mockups (Point 14 / T0)

Static HTML mockups of the Tally-replica Accounts screens. No server code; demo data lives in `tally.js`.

Run:

    python -m http.server 5055 --directory mockups/tally
    # open http://127.0.0.1:5055/index.html

Screens: `index.html` (Gateway), `voucher.html?type=Payment|Receipt|Contra|Journal` (add `&alter=1` for Alter),
`invoice.html?type=Sales|Purchase`, `daybook.html`, `trial_balance.html`, `group_summary.html?g=...`, `ledger.html?l=...`,
`profit_loss.html`, `balance_sheet.html`.

Keys: F4 Contra, F5 Payment, F6 Receipt, F7 Journal, F8 Sales, F9 Purchase, Alt+G Go To, Ctrl+A Accept,
Up/Down + Enter on reports (drill-down: Trial Balance -> Group -> Ledger -> Voucher Alter), Esc back.

Theme: layout and keys follow Tally, colours follow the Nrupex theme (`app/static/js/theme.js`).
Product selection (Sales / Purchase item rows): Category, then each attribute in order, then the product (same as the quotation picker).

Status: built from TallyHelp screenshots and help pages, NOT verified against a real Tally installation.
Gateway of Tally layout is from memory. Review with the client's accountant before T1 code.

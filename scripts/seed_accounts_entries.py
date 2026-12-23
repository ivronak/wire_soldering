# Live (portal) ERP me accounts ke "real jaisa" voucher jodta hai taaki client Tally view me Day Book, Ledger, Balance Sheet, Cash Flow,
# Ratio Analysis wagairah asli data ki tarah chala kar dekh sake. Kuch delete / overwrite nahi karta, sirf add karta hai.
#   venv/bin/python scripts/seed_accounts_entries.py        (app ke folder se; app ki asli instance/erp.db par chalta hai)
# Kya jodta hai (Aug se Dec 2026): factory ke kharche ke ledger, HDFC term loan, machinery, har mahine ka kiraya / bijli / salary / phone,
# loan ki EMI (mool + byaaj), cash nikalna (Contra), cash kharche, customers se on-account receipts, vendor ko payment.
# Sab post_voucher se (double-entry), isliye Balance Sheet hamesha milti hai. Dobara chalane par safe: Factory Rent ledger ho to ruk jaata hai.
# Chalane se pehle DB ka backup lo. Purchase / Production / Sales ke documents isme nahi hain (wo module ke apne flow se bante hain).
import sys
from datetime import date

from app import app
from app.accounts import posting
from app.accounts.masters import create_ledger
from app.extensions import db
from app.models import ChartOfAccountsGroup, Ledger, User

ctx = app.app_context()
ctx.push()
print("Database:", db.engine.url)
TODAY = date.today()

if Ledger.query.filter_by(name="Factory Rent").first():
    print("Factory Rent ledger already exists - seed was already run. Nothing changed.")
    sys.exit(0)

admin = User.query.filter(User.is_active == True).order_by(User.id).first()      # noqa: E712
admin_id = admin.id


def group(name):
    g = ChartOfAccountsGroup.query.filter_by(name=name, is_deleted=False).first()
    if g is None:
        raise SystemExit("Group missing: " + name)
    return g


def ledger(name):
    row = Ledger.query.filter_by(name=name).first()
    if row is None:
        raise SystemExit("Ledger missing: " + name)
    return row


def new_ledger(name, group_name):
    create_ledger(name, group(group_name).id, 0, "Dr", created_by_id=admin_id)
    db.session.flush()


# ---- naye ledger ----
for name, grp in [("Factory Rent", "Indirect Expenses"), ("Electricity Charges", "Indirect Expenses"), ("Salaries & Wages", "Indirect Expenses"),
                  ("Telephone & Internet", "Indirect Expenses"), ("Office Expenses", "Indirect Expenses"), ("Freight & Cartage", "Indirect Expenses"),
                  ("Bank Charges", "Indirect Expenses"), ("Interest on Term Loan", "Indirect Expenses"), ("Repairs & Maintenance", "Indirect Expenses"),
                  ("Professional Fees", "Indirect Expenses"), ("Plant & Machinery", "Fixed Assets"), ("Office Furniture & Equipment", "Fixed Assets"),
                  ("HDFC Term Loan", "Secured Loans"), ("Interest Received", "Indirect Incomes")]:
    new_ledger(name, grp)
db.session.commit()

bank, cash = ledger("HDFC Bank"), ledger("Cash")
rent, power, salary = ledger("Factory Rent"), ledger("Electricity Charges"), ledger("Salaries & Wages")
phone, office, freight = ledger("Telephone & Internet"), ledger("Office Expenses"), ledger("Freight & Cartage")
charges, interest, repairs = ledger("Bank Charges"), ledger("Interest on Term Loan"), ledger("Repairs & Maintenance")
fees, machinery, furniture = ledger("Professional Fees"), ledger("Plant & Machinery"), ledger("Office Furniture & Equipment")
loan, interest_in = ledger("HDFC Term Loan"), ledger("Interest Received")
auto, capital = ledger("Auto Components Ltd"), ledger("Anil Shah Capital")

count = 0


def v(vtype, when, lines, narration):
    global count
    if when > TODAY:
        return
    posting.post_voucher(vtype, when, lines, narration=narration, source_type="manual", created_by_id=admin_id)
    count += 1


# ---- Aug 2026: capital, term loan, machinery, furniture ----
v("Receipt", date(2026, 8, 1), [(bank, "Dr", 3000000), (capital, "Cr", 3000000)], "Additional capital brought in by proprietor")
v("Journal", date(2026, 8, 3), [(bank, "Dr", 800000), (loan, "Cr", 800000)], "HDFC term loan disbursed for machinery (loan a/c ending 4471)")
v("Payment", date(2026, 8, 5), [(machinery, "Dr", 650000), (bank, "Cr", 650000)], "Wire drawing machine - advance and balance paid to supplier")
v("Payment", date(2026, 8, 7), [(furniture, "Dr", 48500), (bank, "Cr", 48500)], "Office table, chairs and two computers")
v("Payment", date(2026, 8, 8), [(rent, "Dr", 45000), (bank, "Cr", 45000)], "Factory rent - Aug 2026")
v("Contra", date(2026, 8, 12), [(cash, "Dr", 30000), (bank, "Cr", 30000)], "Cash withdrawn for petty expenses")
v("Payment", date(2026, 8, 14), [(office, "Dr", 4200), (cash, "Cr", 4200)], "Stationery and tea - cash")
v("Payment", date(2026, 8, 30), [(salary, "Dr", 168000), (bank, "Cr", 168000)], "Salary - Aug 2026 (14 staff)")
v("Payment", date(2026, 8, 31), [(phone, "Dr", 2950), (bank, "Cr", 2950)], "Broadband and mobile bills - Aug 2026")

# ---- Sep 2026 ----
v("Payment", date(2026, 9, 3), [(rent, "Dr", 45000), (bank, "Cr", 45000)], "Factory rent - Sep 2026")
v("Payment", date(2026, 9, 10), [(power, "Dr", 41850), (bank, "Cr", 41850)], "Electricity bill - Aug 2026")
v("Payment", date(2026, 9, 12), [(repairs, "Dr", 6800), (cash, "Cr", 6800)], "Furnace burner repair - cash")
v("Payment", date(2026, 9, 15), [(loan, "Dr", 17500), (interest, "Dr", 8200), (bank, "Cr", 25700)], "Term loan EMI - Sep 2026")
v("Payment", date(2026, 9, 25), [(freight, "Dr", 7400), (bank, "Cr", 7400)], "Transport for raw material - Sep 2026")
v("Payment", date(2026, 9, 29), [(salary, "Dr", 171500), (bank, "Cr", 171500)], "Salary - Sep 2026")
v("Payment", date(2026, 9, 30), [(charges, "Dr", 590), (bank, "Cr", 590)], "Bank charges and cheque book")

# ---- Oct 2026 ----
v("Payment", date(2026, 10, 3), [(rent, "Dr", 45000), (bank, "Cr", 45000)], "Factory rent - Oct 2026")
v("Contra", date(2026, 10, 6), [(cash, "Dr", 25000), (bank, "Cr", 25000)], "Cash withdrawn for petty expenses")
v("Payment", date(2026, 10, 9), [(office, "Dr", 3150), (cash, "Cr", 3150)], "Printing and courier - cash")
v("Payment", date(2026, 10, 10), [(power, "Dr", 47260), (bank, "Cr", 47260)], "Electricity bill - Sep 2026")
v("Payment", date(2026, 10, 15), [(loan, "Dr", 17750), (interest, "Dr", 7950), (bank, "Cr", 25700)], "Term loan EMI - Oct 2026")
v("Receipt", date(2026, 10, 18), [(bank, "Dr", 75000), (auto, "Cr", 75000)], "Advance received from Auto Components Ltd")
v("Payment", date(2026, 10, 22), [(fees, "Dr", 12000), (bank, "Cr", 12000)], "CA fees - GST returns and books, quarter ending Sep 2026")
v("Payment", date(2026, 10, 30), [(salary, "Dr", 171500), (bank, "Cr", 171500)], "Salary - Oct 2026")
v("Payment", date(2026, 10, 31), [(phone, "Dr", 2950), (bank, "Cr", 2950)], "Broadband and mobile bills - Oct 2026")

# ---- Nov 2026 ----
v("Payment", date(2026, 11, 3), [(rent, "Dr", 45000), (bank, "Cr", 45000)], "Factory rent - Nov 2026")
v("Payment", date(2026, 11, 10), [(power, "Dr", 44120), (bank, "Cr", 44120)], "Electricity bill - Oct 2026")
v("Payment", date(2026, 11, 14), [(freight, "Dr", 9100), (bank, "Cr", 9100)], "Transport for raw material - Nov 2026")
v("Payment", date(2026, 11, 15), [(loan, "Dr", 18000), (interest, "Dr", 7700), (bank, "Cr", 25700)], "Term loan EMI - Nov 2026")
v("Receipt", date(2026, 11, 20), [(bank, "Dr", 1850), (interest_in, "Cr", 1850)], "Interest credited on savings - Q2")
v("Payment", date(2026, 11, 24), [(repairs, "Dr", 5400), (bank, "Cr", 5400)], "Compressor service")
v("Payment", date(2026, 11, 29), [(salary, "Dr", 173000), (bank, "Cr", 173000)], "Salary - Nov 2026")
v("Payment", date(2026, 11, 30), [(phone, "Dr", 2950), (bank, "Cr", 2950)], "Broadband and mobile bills - Nov 2026")

# ---- Dec 2026 ----
v("Payment", date(2026, 12, 3), [(rent, "Dr", 45000), (bank, "Cr", 45000)], "Factory rent - Dec 2026")
v("Contra", date(2026, 12, 8), [(cash, "Dr", 20000), (bank, "Cr", 20000)], "Cash withdrawn for petty expenses")
v("Payment", date(2026, 12, 11), [(power, "Dr", 46380), (bank, "Cr", 46380)], "Electricity bill - Nov 2026")
v("Payment", date(2026, 12, 15), [(loan, "Dr", 18250), (interest, "Dr", 7450), (bank, "Cr", 25700)], "Term loan EMI - Dec 2026")
v("Payment", date(2026, 12, 16), [(office, "Dr", 2800), (cash, "Cr", 2800)], "Office cleaning and tea - cash")
v("Payment", date(2026, 12, 18), [(charges, "Dr", 354), (bank, "Cr", 354)], "Bank charges")
v("Payment", date(2026, 12, 21), [(fees, "Dr", 6000), (bank, "Cr", 6000)], "CA fees - TDS and audit consultation")

db.session.commit()
print("Done. Vouchers added:", count)

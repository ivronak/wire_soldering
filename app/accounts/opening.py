# Accounts A2: party (Customer / Vendor) ledger ka opening balance voucher se likhna + purane balance ka backfill + tally.
# Idea: ledger ka "pichhla sab kuch" ek Opening voucher me jaata hai: party ledger ek taraf, system ledger "Opening Balance Adjustment" doosri taraf.
# Sign rule (project): balance me Cr = plus, Dr = minus. Plus balance (vendor ko dena / customer ka advance) = party ledger Cr;
# minus balance (customer se lena) = party ledger Dr.
# T1d: Ledger.current_balance ab column nahi, vouchers se nikalta hai (models.py). Purane balance ka farak migration a1d4f7c2b9e3 ne ek baar Opening voucher me daal diya.
# Flow doc: accounts_flow_2026_11_25.md §7.
from datetime import date

from app.accounts.posting import paise, post_voucher, system_ledger
from app.models import ChartOfAccountsGroup, Ledger, VoucherEntry

SOURCE = "ledger_opening"


def post_opening(ledger, signed_amount, voucher_date=None, created_by_id=None, narration=None):
    """signed_amount = Cr plus / Dr minus. Zero ho to kuch nahi banta (None). Voucher lautata hai, commit caller karta hai."""
    cents = paise(signed_amount)
    if cents == 0:
        return None
    counter = system_ledger("opening_balance")
    party_side, counter_side = ("Cr", "Dr") if cents > 0 else ("Dr", "Cr")
    amount = abs(cents) / 100
    return post_voucher("Opening", voucher_date or date.today(), [(ledger, party_side, amount), (counter, counter_side, amount)],
                        narration=narration or "Opening balance - %s" % ledger.name, source_type=SOURCE, source_id=ledger.id,
                        created_by_id=created_by_id)


def party_ledgers():
    # Customer / Vendor ke apne ledger = Sundry Debtors / Sundry Creditors group me (A3 ke baad bank ledger bhi system_key ke bina bante hain, wo party nahi)
    return (Ledger.query.join(ChartOfAccountsGroup, Ledger.group_id == ChartOfAccountsGroup.id)
            .filter(Ledger.is_system == False, Ledger.system_key.is_(None), ChartOfAccountsGroup.name.in_(("Sundry Debtors", "Sundry Creditors")))   # noqa: E712
            .order_by(Ledger.id).all())

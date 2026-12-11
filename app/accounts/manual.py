# Accounts A6: hath se banaye voucher (Payment, Receipt, Journal, Contra) + unka reverse.
# Auto-posting wale voucher (invoice, receipt...) yahan se reverse nahi hote — unka document cancel karo (A3 / A4 / A5).
# Party ledger ka balance (Ledger.current_balance) ab seedha vouchers se nikalta hai (T1d), isliye yahan alag se kuch sync nahi karna padta.
from app.accounts.party import is_party_group
from app.accounts.posting import VoucherError, alter_voucher, delete_voucher, post_voucher, reverse_voucher
from app.models import ChartOfAccountsGroup, Ledger

MANUAL_TYPES = ("Payment", "Receipt", "Journal", "Contra")
MANUAL_SOURCE = "manual"
CASH_BANK_GROUPS = ("Cash-in-hand", "Bank Accounts")


def is_party(ledger):
    return is_party_group(ledger.group)


def is_cash_bank(ledger):
    return ledger.group is not None and ledger.group.name in CASH_BANK_GROUPS


def _check_rules(voucher_type, lines):
    cash_dr = any(is_cash_bank(l) and s == "Dr" for l, s, _a in lines)
    cash_cr = any(is_cash_bank(l) and s == "Cr" for l, s, _a in lines)
    if voucher_type == "Payment" and not cash_cr:
        raise VoucherError("A Payment voucher needs a Cash or Bank ledger on the credit side (money going out).")
    if voucher_type == "Receipt" and not cash_dr:
        raise VoucherError("A Receipt voucher needs a Cash or Bank ledger on the debit side (money coming in).")
    if voucher_type == "Contra" and not all(is_cash_bank(l) for l, _s, _a in lines):
        raise VoucherError("A Contra voucher can only use Cash and Bank ledgers (moving money between them).")
    if voucher_type == "Journal" and any(is_cash_bank(l) for l, _s, _a in lines):
        raise VoucherError("A Journal voucher cannot use Cash or Bank ledgers. Use Payment, Receipt or Contra.")


def post_manual(voucher_type, voucher_date, lines, narration, created_by_id=None):
    """lines = [(ledger, 'Dr'/'Cr', amount)]. Rules check -> voucher -> party balance sync. Commit caller karta hai. VoucherError par message user ko dikha sakte hain."""
    if voucher_type not in MANUAL_TYPES:
        raise VoucherError("Choose a voucher type.")
    _check_rules(voucher_type, lines)
    return post_voucher(voucher_type, voucher_date, lines, narration=narration, source_type=MANUAL_SOURCE, created_by_id=created_by_id)


def alter_manual(voucher, voucher_date, lines, narration, by_id=None):
    """Tally ka Alter, sirf hath ke (manual) voucher ke liye. Auto-posting wale voucher apne document se badalte hain.
    Party ledger ka balance vouchers se aata hai, isliye alag sync nahi."""
    if voucher.source_type != MANUAL_SOURCE:
        raise VoucherError("Only a manual voucher can be altered here. Alter the original document instead.")
    _check_rules(voucher.voucher_type, lines)
    alter_voucher(voucher, voucher_date, lines, narration=narration, by_id=by_id)
    return voucher


def reverse_manual(voucher, reason, voucher_date=None, created_by_id=None):
    if voucher.source_type != MANUAL_SOURCE:
        raise VoucherError("Only a manual voucher can be reversed here. Cancel the original document instead.")
    return reverse_voucher(voucher, reason, voucher_date=voucher_date, created_by_id=created_by_id)


def delete_manual(voucher, by_id=None):
    if voucher.source_type != MANUAL_SOURCE:
        raise VoucherError("Only a manual voucher can be deleted here. Cancel the original document instead.")
    delete_voucher(voucher, by_id=by_id)


def pickable_ledgers():
    # Voucher me chunne layak ledger: active, group ke hisaab se sorted
    return (Ledger.query.join(ChartOfAccountsGroup, Ledger.group_id == ChartOfAccountsGroup.id)
            .filter(Ledger.is_active == True)       # noqa: E712
            .order_by(ChartOfAccountsGroup.name, Ledger.name).all())

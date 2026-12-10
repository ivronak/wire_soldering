# Accounts command line tool. "flask accounts-backfill": purane documents ke wo voucher banata hai jo us waqt nahi bane the
# (production ka fixed cost, opening stock, dispatch ke packing box, stock adjustment). Jo pehle se ban chuke unhe nahi chhoota, dobara chalana safe hai.
# (T1d: party ke purane balance ka Opening-voucher backfill aur "accounts-tally" hata diye — balance ab sirf vouchers se aata hai, drift ho hi nahi sakta.)
import click

from app.extensions import db


def register_cli(app):
    @app.cli.command("accounts-backfill")
    def accounts_backfill_command():
        from app.accounts.autopost import backfill_stock_vouchers
        from app.accounts.fixedcost import backfill as fixed_cost_backfill
        fixed = fixed_cost_backfill()
        stock = backfill_stock_vouchers()
        db.session.commit()
        print("Fixed cost vouchers made for existing outputs: %d." % len(fixed))
        print("Stock vouchers made (opening stock, packing boxes, adjustments): %d." % len(stock))
        for voucher in stock:
            print("  %s  %s  %.2f" % (voucher.voucher_no, voucher.narration, voucher.total_amount))

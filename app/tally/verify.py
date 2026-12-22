# 8.3: Entry verify. Accountant voucher check karke "Verified" nishaan lagaye (Alt+V Day Book / voucher screen par), galti ho to hata de.
# Ye sirf nishaan hai: figures, reports aur Alter par koi rok nahi. Haan, voucher Alter hote hi nishaan apne aap hat jaata hai (posting.alter_voucher),
# kyunki badli hui entry ko "check ho chuki" nahi kehna chahiye. Kaun kar sakta hai: jiske paas Vouchers ka Edit hai (guard_map).
# Kab, kisne: voucher par (verified_at / verified_by) + edit log + audit log.
from flask import jsonify, url_for

from app.accounts.posting import log_voucher
from app.auth import service as auth_service
from app.extensions import db
from app.models import Voucher
from app.timeutil import to_ist, utc_now
from app.tally.routes import tally_bp


def can_verify(voucher):
    """Sirf chalu asli voucher: cancel ho chuka, ulta (reversal) ya hata hua voucher verify nahi hota."""
    return voucher.status == "Posted" and voucher.reverses_voucher_id is None


def _fail(message, status=400):
    return jsonify(success=False, error=message), status


@tally_bp.route("/tally/voucher/<int:voucher_id>/verify", methods=["POST"])
def voucher_verify(voucher_id):
    voucher = db.get_or_404(Voucher, voucher_id)
    if not can_verify(voucher):
        return _fail("Only a live voucher can be verified. A cancelled or reversal voucher cannot.")
    if voucher.verified_at is not None:
        return _fail("%s is already verified." % voucher.voucher_no)
    user_id = auth_service.actor_id()
    voucher.verified_at, voucher.verified_by_id = utc_now(), user_id
    log_voucher(voucher, "Verified", by_id=user_id)
    auth_service.audit("voucher.verify", "voucher", voucher.id, {"no": voucher.voucher_no})
    db.session.commit()
    return jsonify(success=True, message="Voucher %s verified." % voucher.voucher_no, redirect=None, unverify_url=urls(voucher)[1], tip=tip(voucher))


@tally_bp.route("/tally/voucher/<int:voucher_id>/unverify", methods=["POST"])
def voucher_unverify(voucher_id):
    voucher = db.get_or_404(Voucher, voucher_id)
    if voucher.verified_at is None:
        return _fail("%s is not verified." % voucher.voucher_no)
    user_id = auth_service.actor_id()
    voucher.verified_at = voucher.verified_by_id = None
    log_voucher(voucher, "Unverified", by_id=user_id)
    auth_service.audit("voucher.unverify", "voucher", voucher.id, {"no": voucher.voucher_no})
    db.session.commit()
    return jsonify(success=True, message="Verification removed from %s." % voucher.voucher_no, redirect=None, verify_url=urls(voucher)[0] or "")


def tip(voucher):
    """Verified nishaan par mouse rakhne par: kisne, kab (IST)."""
    if voucher.verified_at is None:
        return ""
    who = voucher.verified_by.full_name if voucher.verified_by else "someone"
    return "Verified by %s on %s" % (who, to_ist(voucher.verified_at).strftime("%d-%b-%Y %H:%M"))


def urls(voucher):
    """(verify url, unverify url) — jo is voucher par chal sakta hai wahi; dono None = nishaan nahi lag sakta."""
    if voucher.verified_at is not None:
        return None, url_for("tally.voucher_unverify", voucher_id=voucher.id)
    if can_verify(voucher):
        return url_for("tally.voucher_verify", voucher_id=voucher.id), None
    return None, None

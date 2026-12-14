# 2.7: GST ke rate-wise ledger (Output CGST 9%, Input IGST 18%...), client ke TallyPrime jaisa. Ledger pehli zaroorat par apne aap banta hai,
# "Duties & Taxes" me, system_key "output_cgst_9" jaisi. autopost.py posting me aur Tally ke preview screen yahi hisaab use karte hain.
# Purane voucher nahi badalte: wo pehle wale "Output CGST" jaise ledger par hi rehte hain.
from app.accounts.posting import system_ledger
from app.extensions import db
from app.models import Ledger
from app.tax import calc_tax, split_tax


def gst_parts(inter, tax_total, line_rates, charges_net=0):
    """line_rates = [(tax se pehle ki value, GST %)]. Return: [(head, rate, amount)], jinka jod hamesha document ka tax_total.
    rate = us ledger ka % (CGST / SGST me aadha). rate None = rate pata nahi, bina rate wale purane ledger me."""
    total = round(float(tax_total or 0), 2)
    by_rate = calc_tax(line_rates, charges_net)["by_rate"]
    slabs = [[rate, round(values["tax"], 2)] for rate, values in sorted(by_rate.items()) if rate > 0]
    if not slabs:
        slabs = [[None, total]]
    # Document par likha tax hi sach hai: paise ka farak ho to sabse bade slab me
    biggest = max(slabs, key=lambda slab: slab[1])
    biggest[1] = round(biggest[1] + total - sum(tax for _rate, tax in slabs), 2)
    if inter:
        return [("igst", rate, tax) for rate, tax in slabs]

    # CGST / SGST: poore bill ka CGST wahi rahe jo print par hai (split_tax of total), isliye aakhri slab me "baaki"
    cgst_total, given, parts = split_tax(total)[0], 0.0, []
    for index, (rate, tax) in enumerate(slabs):
        cgst = round(cgst_total - given, 2) if index == len(slabs) - 1 else split_tax(tax)[0]
        given = round(given + cgst, 2)
        half = None if rate is None else rate / 2
        parts.append(("cgst", half, cgst))
        parts.append(("sgst", half, round(tax - cgst, 2)))
    return parts


def ledger_name(direction, head, rate):
    name = "%s %s" % (direction.title(), head.upper())
    return name if rate is None else "%s %g%%" % (name, rate)


def rate_ledger(direction, head, rate):
    """direction "output" (bikri) / "input" (kharid). Us rate ka ledger; na ho to yahin banta hai."""
    base = system_ledger("%s_%s" % (direction, head))
    if rate is None:
        return base
    key = "%s_%s_%g" % (direction, head, rate)
    ledger = Ledger.query.filter_by(system_key=key).first()
    if ledger is not None:
        return ledger
    name = ledger_name(direction, head, rate)
    # Usi naam ka ledger haath se pehle bana ho to usi ko apna lo, do "Output CGST 9%" na banein
    ledger = Ledger.query.filter(Ledger.group_id == base.group_id, Ledger.system_key.is_(None), db.func.lower(Ledger.name) == name.lower()).first()
    if ledger is None:
        ledger = Ledger(name=name, group_id=base.group_id, opening_balance=0, opening_balance_type="Dr")
        db.session.add(ledger)
    ledger.system_key, ledger.is_system, ledger.is_active = key, True, True
    db.session.flush()
    return ledger


def preview_lines(direction, inter, tax_total, line_rates, charges_net=0):
    # Screen par Tally jaisi GST lines: [{"name": "Output CGST 9%", "amount": 9900.0}] (yahan ledger nahi banta)
    return [{"name": ledger_name(direction, head, rate), "amount": amount}
            for head, rate, amount in gst_parts(inter, tax_total, line_rates, charges_net) if round(amount * 100)]

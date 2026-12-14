# 4.3: Saal (1 April - 31 March) ka GST hisaab, audit ke liye. Koi naya niyam nahi: GSTR-1 aur GSTR-3B wali hi lines ko
# poore saal ka jod aur mahine-wise dikhata hai, aur ledger se milata hai. Sirf padhta hai. Screen: app/tally/gst_annual.py.
from datetime import date

from app.accounts import gstr1 as G
from app.accounts import gstr3b as B
from app.accounts.autopost import SRC_INVOICE, SRC_PURCHASE, SRC_PURCHASE_RETURN, SRC_RETURN
from app.accounts.fy import FY_START_MONTH, fy_bounds
from app.accounts.gstr1_export import rupees
from app.models import Ledger, Voucher, VoucherEntry
from app.xlsx import workbook

HEADS = B.HEADS
MONEY = B.MONEY


def months_of(start_year):
    return [(start_year + (FY_START_MONTH + i - 1) // 12, (FY_START_MONTH + i - 1) % 12 + 1) for i in range(12)]


def bounds(start_year):
    return fy_bounds("%d-%02d" % (start_year, (start_year + 1) % 100))


def total(entries):
    out = B.total(entries)
    out["count"] = len({(e["doc"]["source"], e["doc"]["id"]) for e in entries})
    return out


def _ledger_tax(prefix, sources, side, first, last):
    """Bill / note ke voucher me GST ledger ka jod (paise), head-wise. Cancel ka ulta voucher apni tareekh par ghatata hai."""
    out = dict.fromkeys(HEADS, 0)
    rows = (VoucherEntry.query.join(Voucher, Voucher.id == VoucherEntry.voucher_id).join(Ledger, Ledger.id == VoucherEntry.ledger_id)
            .filter(Voucher.source_type.in_(sources), Voucher.status != "Deleted", Voucher.voucher_date >= first,
                    Voucher.voucher_date <= last, Ledger.system_key.like(prefix + "%")).all())
    for row in rows:
        out[row.ledger.system_key.split("_")[1]] += G.paise(row.amount) * (1 if row.side == side else -1)
    out["tax"] = sum(out[head] for head in HEADS)
    return out


def build(start_year, company_code=""):
    months = months_of(start_year)
    first, last = bounds(start_year)
    sales = G.build(months, company_code)
    buys = B.purchases(months)
    entries, itc, nil_in = sales["entries"], buys["itc"], buys["nil"]

    taxed = [e for e in entries if e["section"] != "nil"]
    notes = [e for e in taxed if e["doc"]["original"]]
    bills = [e for e in taxed if not e["doc"]["original"]]
    liability = [("Taxable sales to registered persons (B2B)", total([e for e in bills if e["doc"]["gstin"]])),
                 ("Taxable sales to unregistered persons (B2C)", total([e for e in bills if not e["doc"]["gstin"]])),
                 ("Less: credit notes", total(notes)),
                 ("Nil rated and exempted sales", total([e for e in entries if e["section"] == "nil"]))]
    credit = [("ITC on purchase bills", total([e for e in itc if e["doc"]["kind"] == "Purchase"])),
              ("Less: debit notes", total([e for e in itc if e["doc"]["kind"] == "Debit note"]))]

    filed1, filed3 = G.filed_months(), G.filed_months(B.FILED_PREFIX)
    monthly = []
    for month in months:
        sold = total([e for e in entries if e["month"] == month])
        bought = total([e for e in itc if e["month"] == month])
        monthly.append({"key": G.month_key(month), "label": G.month_label(month), "sales": sold["taxable"], "tax": sold["tax"],
                        "itc": bought["tax"], "difference": sold["tax"] - bought["tax"],
                        "gstr1": month in filed1, "gstr3b": month in filed3})

    sales_total, itc_total = total(entries), total(itc)
    checks = [("Output GST", sales_total["tax"], _ledger_tax("output", [SRC_INVOICE, SRC_RETURN], "Cr", first, last)["tax"]),
              ("Input GST", itc_total["tax"], _ledger_tax("input", [SRC_PURCHASE, SRC_PURCHASE_RETURN], "Dr", first, last)["tax"])]

    return {"months": months, "first": first, "last": last, "entries": entries, "itc": itc, "nil_in": nil_in,
            "liability": liability, "sales_total": sales_total, "credit": credit, "itc_total": itc_total, "nil_in_total": total(nil_in),
            "monthly": monthly, "checks": [{"name": n, "report": r, "ledger": l, "difference": l - r} for n, r, l in checks],
            "sales_problems": len(sales["problems"]), "sales_manual": len(G.manual_tax_vouchers(first, last)),
            "buy_problems": len(buys["problems"]), "buy_manual": len(B.manual_input_vouchers(first, last))}


# ---------------- HSN summary ----------------

def _add_hsn(rows, line, qty, part):
    row = rows.setdefault((line["hsn"], line["uqc"], line["rate"]),
                          {"hsn": line["hsn"], "uqc": line["uqc"], "rate": line["rate"], "items": [], "qty": 0.0,
                           "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0})
    if line["item"] not in row["items"]:
        row["items"].append(line["item"])
    row["qty"] = round(row["qty"] + qty, 4)
    for key in MONEY:
        row[key] += part[key]


def _hsn_rows(rows):
    out = [rows[key] for key in sorted(rows)]
    for row in out:
        row["tax"] = sum(row[head] for head in HEADS)
    return out


def hsn_outward(data):
    # GSTR-1 wala hi HSN summary, B2B aur B2C ko ek line me joda hua
    rows = {}
    for row in G.hsn_summary(data["entries"]):
        for item in row["items"]:
            _add_hsn(rows, dict(row, item=item), 0, dict.fromkeys(MONEY, 0))
        _add_hsn(rows, dict(row, item=row["items"][0]), row["qty"], row)
    return _hsn_rows(rows)


def hsn_inward(data):
    """Kharid ka HSN summary. Har entry ki raqam us bill ki lines me baanti jaati hai; aakhri line ko "baaki"."""
    rows = {}
    for entries, taxed in ((data["itc"], True), (data["nil_in"], False)):
        for entry in entries:
            lines = [l for l in entry["doc"]["lines"] if bool(l["rate"]) == taxed]
            if not lines:
                continue
            weights = {"taxable": [l["taxable"] for l in lines]}
            for head in HEADS:
                weights[head] = [l["taxable"] * l["rate"] for l in lines]
            given = dict.fromkeys(MONEY, 0)
            for index, line in enumerate(lines):
                part = {}
                for key in MONEY:
                    whole = sum(weights[key])
                    if index == len(lines) - 1:
                        part[key] = entry[key] - given[key]
                    else:
                        part[key] = int(round(entry[key] * weights[key][index] / whole)) if whole else 0
                    given[key] += part[key]
                _add_hsn(rows, line, entry["sign"] * line["qty"], part)
    return _hsn_rows(rows)


# ---------------- Excel (auditor / CA ke liye) ----------------

def build_excel(data, label, gstin, legal_name):
    money = ["Taxable Value", "IGST", "CGST", "SGST", "Tax Amount"]

    def amounts(row):
        return [rupees(row[key]) for key in MONEY + ("tax",)]

    summary = [["Sales: " + name] + amounts(row) for name, row in data["liability"]]
    summary.append(["Sales: total"] + amounts(data["sales_total"]))
    summary += [["Purchases: " + name] + amounts(row) for name, row in data["credit"]]
    summary.append(["Purchases: net ITC"] + amounts(data["itc_total"]))
    summary.append(["Purchases: exempt and nil rated"] + amounts(data["nil_in_total"]))
    summary += [[], ["Tax check", "As per this report", "As per ledgers", "Difference"]]
    summary += [[c["name"], rupees(c["report"]), rupees(c["ledger"]), rupees(c["difference"])] for c in data["checks"]]
    summary += [[], ["Not included in this report"], ["Sales documents to correct", data["sales_problems"]],
                ["Accounting vouchers with Output GST", data["sales_manual"]], ["Purchase documents to correct", data["buy_problems"]],
                ["Accounting vouchers with Input GST", data["buy_manual"]],
                [], ["Company", legal_name], ["GSTIN", gstin], ["Financial year", label]]

    monthly = [[m["label"], rupees(m["sales"]), rupees(m["tax"]), rupees(m["itc"]), rupees(m["difference"]),
                "Filed" if m["gstr1"] else "", "Filed" if m["gstr3b"] else ""] for m in data["monthly"]]

    def hsn(rows):
        return [[r["hsn"], ", ".join(r["items"]), r["uqc"], float(r["qty"]), r["rate"]] + amounts(r) for r in rows]

    def register(entries):
        return [[G.month_label(e["month"]), e["doc"]["date"].strftime("%d-%m-%Y"), e["doc"]["no"], e["doc"]["party"], e["doc"]["gstin"]]
                + amounts(e) + [e["note"]] for e in entries]

    hsn_head = ["HSN/SAC", "Description", "UQC", "Quantity", "Rate"] + money
    register_head = ["Return Month", "Date", "Voucher No", "Party", "GSTIN"] + money + ["Note"]
    return workbook([("Summary", ["Particulars"] + money, summary),
                     ("Month wise", ["Month", "Taxable Sales", "Tax on Sales", "ITC", "Difference", "GSTR-1", "GSTR-3B"], monthly),
                     ("HSN outward", hsn_head, hsn(hsn_outward(data))),
                     ("HSN inward", hsn_head, hsn(hsn_inward(data))),
                     ("Sales", register_head, register(sorted(data["entries"], key=lambda e: (e["doc"]["date"], e["doc"]["no"])))),
                     ("Purchases", register_head, register(sorted(data["itc"] + data["nil_in"], key=lambda e: (e["doc"]["date"], e["doc"]["no"]))))])

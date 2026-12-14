# 3.5: GSTR-1 ko file me nikalna. JSON = GST portal / offline tool par upload ke liye; Excel = CA ke liye. Hisaab app/accounts/gstr1.py ka hi.
# Dhyan: JSON ka format GSTN ke offline tool jaisa rakha hai, portal par upload karke abhi jaancha nahi gaya.
# Amendment (file hone ke baad ka cancel) JSON me JAAN-BOOJH kar nahi: wo portal par haath se / CA se. Excel me aate hain.
from app.accounts import gstr1 as G
from app.xlsx import workbook

VERSION = "GST3.2.4"
AMENDED = ("b2b_amend", "b2cl_amend", "cdnr_amend", "cdnur_amend", "b2cs_amend")


def rupees(paise):
    return round(paise / 100.0, 2)


def _day(value):
    return value.strftime("%d-%m-%Y")


def _taxes(inter, slab):
    out = {"txval": rupees(slab["taxable"]), "csamt": 0}
    if inter:
        out["iamt"] = rupees(slab["igst"])
    else:
        out["camt"], out["samt"] = rupees(slab["cgst"]), rupees(slab["sgst"])
    return out


def _items(entry):
    # Credit note ki raqam entry me minus hai; file me ntty "C" hi batata hai ki ghatana hai, isliye yahan plus
    sign = entry["sign"]
    return [{"num": number, "itm_det": dict(rt=slab["rate"], **_taxes(entry["doc"]["inter"], {k: sign * slab[k] for k in ("taxable", "igst", "cgst", "sgst")}))}
            for number, slab in enumerate(entry["slabs"], start=1)]


def amendments(data):
    return [e for e in data["entries"] if e["section"] in AMENDED]


def blockers(data, gstin):
    """JSON banne se pehle jo theek hona zaroori hai (portal reject karega ya return adhoori jaayegi)."""
    out = []
    if not gstin:
        out.append("Fill in the company GST Details.")
    if any(doc["posted_at"] is not None for doc, _why in data["problems"]):
        out.append("Correct the vouchers listed under Needs correction.")
    if any(not row["hsn_ok"] for row in G.hsn_summary(data["entries"])):
        out.append("Give every product on these bills an HSN code of at least 4 digits.")
    return out


def build_json(data, months, gstin):
    year, month = months[-1]
    by = {}
    for entry in data["entries"]:
        by.setdefault(entry["section"], []).append(entry)
    out = {"gstin": gstin, "fp": "%02d%04d" % (month, year), "version": VERSION, "hash": "hash"}

    parties = {}
    for entry in by.get("b2b", []):
        doc = entry["doc"]
        parties.setdefault(doc["gstin"], []).append({"inum": doc["no"], "idt": _day(doc["date"]), "val": rupees(doc["value"]), "pos": doc["state_code"],
                                                     "rchrg": "N", "inv_typ": "R", "itms": _items(entry)})
    if parties:
        out["b2b"] = [{"ctin": ctin, "inv": parties[ctin]} for ctin in sorted(parties)]

    states = {}
    for entry in by.get("b2cl", []):
        doc = entry["doc"]
        states.setdefault(doc["state_code"], []).append({"inum": doc["no"], "idt": _day(doc["date"]), "val": rupees(doc["value"]), "itms": _items(entry)})
    if states:
        out["b2cl"] = [{"pos": pos, "inv": states[pos]} for pos in sorted(states)]

    # B2C Small: bill-wise nahi, State + rate ka jod (credit note ghat kar)
    small = {}
    for entry in by.get("b2cs", []):
        for slab in entry["slabs"]:
            row = small.setdefault((entry["doc"]["inter"], entry["doc"]["state_code"], slab["rate"]), dict.fromkeys(("taxable", "igst", "cgst", "sgst"), 0))
            for key in row:
                row[key] += slab[key]
    if small:
        out["b2cs"] = [dict(sply_ty="INTER" if inter else "INTRA", pos=pos, typ="OE", rt=rate, **_taxes(inter, row))
                       for (inter, pos, rate), row in sorted(small.items())]

    nil = {}
    for entry in by.get("nil", []):
        doc = entry["doc"]
        kind = "INTR%sB2%s" % ("" if doc["inter"] else "A", "B" if (doc["original"] or doc)["gstin"] else "C")
        nil[kind] = nil.get(kind, 0) + entry["taxable"]
    if nil:
        out["nil"] = {"inv": [{"sply_ty": kind, "nil_amt": rupees(value), "expt_amt": 0, "ngsup_amt": 0} for kind, value in sorted(nil.items())]}

    def note(entry):
        doc = entry["doc"]
        return {"ntty": "C", "nt_num": doc["no"], "nt_dt": _day(doc["date"]), "val": rupees(doc["value"]), "pos": doc["state_code"], "rchrg": "N", "itms": _items(entry)}

    notes = {}
    for entry in by.get("cdnr", []):
        notes.setdefault(entry["doc"]["original"]["gstin"], []).append(dict(note(entry), inv_typ="R"))
    if notes:
        out["cdnr"] = [{"ctin": ctin, "nt": notes[ctin]} for ctin in sorted(notes)]
    if by.get("cdnur"):
        out["cdnur"] = [dict(note(entry), typ="B2CL") for entry in by["cdnur"]]

    hsn = {}
    for row in G.hsn_summary(data["entries"]):
        table = hsn.setdefault("hsn_" + row["kind"], [])
        table.append({"num": len(table) + 1, "hsn_sc": row["hsn"], "desc": ", ".join(row["items"])[:30], "uqc": row["uqc"], "qty": round(row["qty"], 2),
                      "rt": row["rate"], "txval": rupees(row["taxable"]), "iamt": rupees(row["igst"]), "camt": rupees(row["cgst"]), "samt": rupees(row["sgst"]), "csamt": 0})
    if hsn:
        out["hsn"] = hsn

    # Table 13: 1 = Invoices for outward supply, 5 = Credit Note
    issued = {}
    for row in G.document_summary(months):
        group = issued.setdefault(5 if row["nature"] == "Credit Note" else 1, [])
        group.append({"num": len(group) + 1, "from": row["first"], "to": row["last"], "totnum": row["count"], "cancel": row["cancelled"], "net_issue": row["net"]})
    if issued:
        out["doc_issue"] = {"doc_det": [{"doc_num": number, "docs": issued[number]} for number in sorted(issued)]}
    return out


# ---------------- Excel (CA ke liye) ----------------

def _document_rows(entries, state_codes_name=True):
    rows = []
    for entry in entries:
        doc = entry["doc"]
        for slab in entry["slabs"]:
            rows.append([doc["gstin"], doc["party"], doc["no"], _day(doc["date"]), rupees(doc["value"]), "%s-%s" % (doc["state_code"], doc["state"]), slab["rate"],
                         rupees(slab["taxable"]), rupees(slab["igst"]), rupees(slab["cgst"]), rupees(slab["sgst"]),
                         doc["original"]["no"] if doc["original"] else "", entry["note"]])
    return rows


def build_excel(data, months, label, gstin, legal_name):
    entries = data["entries"]
    head = ["GSTIN/UIN", "Receiver Name", "Voucher No", "Date", "Voucher Value", "Place Of Supply", "Rate", "Taxable Value", "IGST", "CGST", "SGST", "Against Invoice", "Note"]
    money = ["Taxable Value", "IGST", "CGST", "SGST", "Tax Amount", "Invoice Amount"]

    def amounts(total):
        return [rupees(total[key]) for key in G.AMOUNT_KEYS]

    summary = [[name, G.totals([e for e in entries if e["section"] == key])["count"]] + amounts(G.totals([e for e in entries if e["section"] == key]))
               for key, name in G.SECTIONS]
    summary.append(["Total", G.totals(entries)["count"]] + amounts(G.totals(entries)))
    summary += [[], ["Company", legal_name], ["GSTIN", gstin], ["Period", label]]
    sheets = [("Summary", ["Particulars", "Vch Count"] + money, summary)]
    for name, keys in (("b2b", ("b2b",)), ("b2cl", ("b2cl",)), ("b2cs", ("b2cs",)), ("cdnr", ("cdnr",)), ("cdnur", ("cdnur",)), ("nil", ("nil",)), ("amendments", AMENDED)):
        sheets.append((name, head, _document_rows([e for e in entries if e["section"] in keys])))

    hsn_head = ["HSN", "Description", "UQC", "Total Quantity", "Total Value", "Rate", "Taxable Value", "IGST", "CGST", "SGST"]
    hsn_rows = G.hsn_summary(entries)
    for kind in ("b2b", "b2c"):
        sheets.append(("hsn(%s)" % kind, hsn_head, [[r["hsn"], ", ".join(r["items"]), r["uqc"], r["qty"], rupees(r["amount"]), r["rate"], rupees(r["taxable"]),
                                                     rupees(r["igst"]), rupees(r["cgst"]), rupees(r["sgst"])] for r in hsn_rows if r["kind"] == kind]))
    sheets.append(("docs", ["Nature of Document", "From", "To", "Total Number", "Cancelled", "Net Issued"],
                   [[r["nature"], r["first"], r["last"], r["count"], r["cancelled"], r["net"]] for r in G.document_summary(months)]))
    sheets.append(("needs correction", ["Voucher No", "Date", "Party", "GSTIN", "Voucher Value", "What to correct"],
                   [[d["no"], _day(d["date"]), d["party"], d["gstin"], rupees(d["value"]), why] for d, why in data["problems"]]))
    return workbook(sheets)

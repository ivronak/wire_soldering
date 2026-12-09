# Point 10 (client meeting 3): Dispatch ka "All-in-One" documents panel. Ek challan par saare papers ek jagah:
# Delivery Challan, Tax Invoice, Packing List, Transport Bilty, TC Reports — aur har ek ke saamne checkbox: print / mail-WhatsApp / courier
# (har baar driver ke saath TC nahi jaati). Checkbox sirf yaad-dahani hai (doc_plan), app mail / courier nahi bhejti.
from flask import url_for

from app.models import StageLabQC

DOC_KEYS = ("challan", "invoice", "packing", "bilty", "tc")
DOC_LABELS = {"challan": "Delivery Challan", "invoice": "Tax Invoice", "packing": "Packing List", "bilty": "Transport Bilty", "tc": "TC Reports"}
MODES = (("print", "Print"), ("mail", "Mail / WhatsApp"), ("courier", "Courier"))
DEFAULT_PLAN = {"challan": ["print"], "invoice": ["print"], "packing": ["print"], "bilty": ["print"], "tc": []}


def plan_of(challan):
    # Save kiya hua plan; na ho to default (TC by default kisi me nahi, user tick kare)
    saved = challan.doc_plan if isinstance(challan.doc_plan, dict) else None
    return {key: list((saved or DEFAULT_PLAN).get(key, [])) for key in DOC_KEYS}


def read_plan(form):
    # Form ke plan_<doc>_<mode> checkbox se plan banata hai (sirf jaane-pehchaane doc / mode)
    allowed = {m for m, _label in MODES}
    return {key: [m for m in allowed if form.get(f"plan_{key}_{m}")] for key in DOC_KEYS}


def tc_rows(challan):
    """Challan ke maal ke production orders ke Pass hue Lab QC (TC file ke saath): [{prod_no, stage, qc}]. Har order ke har stage ka sabse naya Pass."""
    rows, seen_orders = [], set()
    for line in challan.lines:
        order = line.batch.production_order if line.batch else None
        if order is None or order.id in seen_orders:
            continue
        seen_orders.add(order.id)
        for stage in order.stages:
            passed = [q for q in stage.lab_qcs if q.result == "Pass" and q.tc_file]
            if passed:
                rows.append({"prod_no": order.prod_no, "stage": stage.stage_name, "qc": passed[-1]})
    return rows


def doc_urls(challan, tc=None):
    """Har document ka print / kholne ka URL. Invoice na bana ho to None. 'tc' = list of urls (party ka naam saath)."""
    urls = {
        "challan": url_for("dispatch.dispatch_print", challan_id=challan.id),
        "invoice": url_for("sales_invoices.invoices_print", invoice_id=challan.invoice_id) if challan.invoice_id else None,
        "packing": url_for("dispatch.dispatch_packing_list", challan_id=challan.id),
        "bilty": url_for("dispatch.dispatch_bilty", challan_id=challan.id),
    }
    party = challan.quotation.customer.name
    urls["tc"] = [url_for("routing.routing_tc_print", qc_id=row["qc"].id, party=party) for row in (tc if tc is not None else tc_rows(challan))]
    return urls

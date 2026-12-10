# Accounts T1: Financial Year (Tally jaisa 1 Apr - 31 Mar). Voucher numbering har type ke liye har FY me 1 se shuru hota hai.
# FY ka mahina ek hi jagah (yahan) rakha hai; kabhi badalna ho to sirf FY_START_MONTH badlo.
# Label: "2026-27" = 1 Apr 2026 se 31 Mar 2027. Voucher.fy column me yahi label store hota hai.
from datetime import date

FY_START_MONTH = 4


def fy_start_year(d):
    # Apr-Dec ki date apne saal ki FY me, Jan-Mar ki date pichhle saal shuru hue FY me aati hai
    return d.year if d.month >= FY_START_MONTH else d.year - 1


def fy_label(d):
    start = fy_start_year(d)
    return "%d-%02d" % (start, (start + 1) % 100)


def fy_bounds(label):
    """'2026-27' -> (date(2026, 4, 1), date(2027, 3, 31))."""
    start = int(label.split("-")[0])
    first = date(start, FY_START_MONTH, 1)
    # FY ka aakhri din = agle FY ke pehle din se ek din pehle
    nxt = date(start + 1, FY_START_MONTH, 1)
    return first, date.fromordinal(nxt.toordinal() - 1)


def current_fy(today=None):
    return fy_label(today or date.today())

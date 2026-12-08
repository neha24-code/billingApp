"""Pure calculation and formatting helpers (no UI, no database)."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal


def r2(x):
    """Round to 2 decimals, half-up (the way invoices are normally rounded)."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def compute_lines(lines, interstate):
    """Work out taxable value, GST and totals for a list of invoice lines.

    Each line needs: qty, rate, discount_pct, gst_rate.
    Intra-state sales split GST equally into CGST + SGST; inter-state is IGST.
    The grand total is rounded to the nearest rupee and the difference is shown
    as "round off".
    """
    out, by_rate = [], {}
    taxable = tax = 0.0
    for ln in lines:
        qty = float(ln["qty"])
        rate = float(ln["rate"])
        disc = float(ln.get("discount_pct") or 0)
        gst = float(ln.get("gst_rate") or 0)
        t = r2(qty * rate * (1 - disc / 100))
        tx = r2(t * gst / 100)
        out.append(dict(ln, qty=qty, rate=rate, discount_pct=disc, gst_rate=gst,
                        taxable=t, tax=tx, amount=r2(t + tx)))
        taxable += t
        tax += tx
        bucket = by_rate.setdefault(gst, [0.0, 0.0])
        bucket[0] += t
        bucket[1] += tx

    taxable, tax = r2(taxable), r2(tax)
    if interstate:
        cgst = sgst = 0.0
        igst = tax
    else:
        cgst = r2(tax / 2)
        sgst = r2(tax - cgst)
        igst = 0.0
    gross = r2(taxable + tax)
    total = float(Decimal(str(gross)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {
        "lines": out,
        "taxable": taxable,
        "tax": tax,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "round_off": r2(total - gross),
        "total": total,
        "gst_summary": [(g, r2(v[0]), r2(v[1])) for g, v in sorted(by_rate.items())],
    }


# ---------------------------------------------------------------- formatting

def fmt_money(x):
    """Indian digit grouping: 1234567.5 -> '12,34,567.50'."""
    x = r2(x or 0)
    neg = x < 0
    ip, dp = f"{abs(x):.2f}".split(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        ip = ",".join(groups) + "," + tail
    return ("-" if neg else "") + ip + "." + dp


def fmt_num(x):
    """Show a quantity / percentage without pointless trailing zeros."""
    s = f"{float(x or 0):.3f}".rstrip("0").rstrip(".")
    return s or "0"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
         "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n):
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")


def _three(n):
    parts = []
    if n // 100:
        parts.append(_ONES[n // 100] + " Hundred")
    if n % 100:
        parts.append(_two(n % 100))
    return " ".join(parts)


def int_words(n):
    """Indian numbering system words (lakh / crore)."""
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(int_words(crore) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def amount_in_words(amount):
    amt = Decimal(str(amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees = int(amt)
    paise = int((amt - rupees) * 100)
    words = "Rupees " + int_words(rupees)
    if paise:
        words += " and " + _two(paise) + " Paise"
    return words + " Only"


# --------------------------------------------------------------------- dates

def parse_date(text):
    """'07-12-2026' (or 07/12/2026) -> '2026-12-07'. Raises ValueError."""
    s = (text or "").strip().replace("/", "-").replace(".", "-")
    try:
        return datetime.strptime(s, "%d-%m-%Y").date().isoformat()
    except ValueError:
        raise ValueError(f"'{text}' is not a valid date. Use DD-MM-YYYY.") from None


def show_date(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return iso or ""


def today_str():
    return date.today().strftime("%d-%m-%Y")


def financial_year(d=None):
    """Indian financial year (1 April - 31 March) containing d, as two date objects."""
    d = d or date.today()
    start_year = d.year if d.month >= 4 else d.year - 1
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def to_number(text, field, maximum=None):
    """Parse a non-negative number typed by the user. Raises ValueError."""
    try:
        v = float(str(text).replace(",", "").strip() or 0)
    except ValueError:
        raise ValueError(f"{field} must be a number.") from None
    if v < 0:
        raise ValueError(f"{field} cannot be negative.")
    if maximum is not None and v > maximum:
        raise ValueError(f"{field} cannot be more than {fmt_num(maximum)}.")
    return v

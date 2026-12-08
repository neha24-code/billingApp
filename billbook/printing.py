"""Printable invoice: an A4 HTML page opened in the browser (Print -> Save as PDF works)."""

import html
import re
import webbrowser

from . import billing as B
from .db import data_dir

CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 12px; color: #222; margin: 0; }
.sheet { max-width: 800px; margin: 16px auto; padding: 24px; border: 1px solid #ccc; background: #fff; }
.top { display: flex; justify-content: space-between; gap: 24px; border-bottom: 2px solid #222;
       padding-bottom: 12px; }
.biz h1 { margin: 0 0 4px; font-size: 22px; }
.title { text-align: right; }
.title h2 { margin: 0 0 6px; font-size: 18px; letter-spacing: 1px; }
.parties { display: flex; justify-content: space-between; gap: 24px; margin: 14px 0; }
.label { font-size: 10px; text-transform: uppercase; color: #666; letter-spacing: .5px; }
table { width: 100%; border-collapse: collapse; }
th, td { border: 1px solid #bbb; padding: 5px 6px; vertical-align: top; }
th { background: #f0f0f0; font-weight: 600; text-align: left; }
.r { text-align: right; white-space: nowrap; }
.bottom { display: flex; justify-content: space-between; gap: 24px; margin-top: 14px; }
.totals td { border: none; padding: 3px 6px; }
.totals .grand td { border-top: 2px solid #222; font-size: 15px; font-weight: 700; }
.words { margin-top: 10px; font-weight: 600; }
.small { font-size: 11px; color: #444; }
.sign { text-align: right; margin-top: 50px; }
.bar { text-align: center; margin: 12px; }
.bar button { font-size: 14px; padding: 6px 18px; cursor: pointer; }
@media print { .bar { display: none; } .sheet { border: none; margin: 0; padding: 0; } }
"""


def _e(text):
    return html.escape(str(text or "")).replace("\n", "<br>")


def render_invoice(s, inv, lines):
    calc = B.compute_lines(lines, inv["interstate"])
    m = B.fmt_money

    rows = []
    for i, ln in enumerate(calc["lines"], 1):
        rows.append(
            f"<tr><td>{i}</td><td>{_e(ln['description'])}</td><td>{_e(ln.get('hsn'))}</td>"
            f"<td class=r>{B.fmt_num(ln['qty'])} {_e(ln.get('unit'))}</td>"
            f"<td class=r>{m(ln['rate'])}</td><td class=r>{B.fmt_num(ln['discount_pct'])}%</td>"
            f"<td class=r>{m(ln['taxable'])}</td><td class=r>{B.fmt_num(ln['gst_rate'])}%</td>"
            f"<td class=r>{m(ln['tax'])}</td><td class=r>{m(ln['amount'])}</td></tr>")

    if inv["interstate"]:
        gst_head = "<th class=r>IGST</th>"
        gst_rows = "".join(
            f"<tr><td>{B.fmt_num(g)}%</td><td class=r>{m(t)}</td><td class=r>{m(tx)}</td></tr>"
            for g, t, tx in calc["gst_summary"])
    else:
        gst_head = "<th class=r>CGST</th><th class=r>SGST</th>"
        gst_rows = "".join(
            f"<tr><td>{B.fmt_num(g)}%</td><td class=r>{m(t)}</td>"
            f"<td class=r>{m(B.r2(tx / 2))}</td><td class=r>{m(B.r2(tx - B.r2(tx / 2)))}</td></tr>"
            for g, t, tx in calc["gst_summary"])

    def total_row(label, value, cls=""):
        return f"<tr class='{cls}'><td>{label}</td><td class=r>{m(value)}</td></tr>"

    totals = total_row("Taxable value", inv["taxable"])
    if inv["interstate"]:
        totals += total_row("IGST", inv["igst"])
    else:
        totals += total_row("CGST", inv["cgst"]) + total_row("SGST", inv["sgst"])
    if inv["round_off"]:
        totals += total_row("Round off", inv["round_off"])
    totals += total_row("Total (&#8377;)", inv["total"], "grand")

    biz_lines = [_e(s.get("address"))]
    if s.get("phone") or s.get("email"):
        biz_lines.append(" &middot; ".join(_e(x) for x in (s.get("phone"), s.get("email")) if x))
    if s.get("gstin"):
        biz_lines.append(f"GSTIN: <b>{_e(s['gstin'])}</b>")
    if s.get("state"):
        biz_lines.append(f"State: {_e(s['state'])}")

    cust_lines = [f"<b>{_e(inv['customer_name'])}</b>", _e(inv.get("customer_address"))]
    if inv.get("customer_phone"):
        cust_lines.append("Phone: " + _e(inv["customer_phone"]))
    if inv.get("customer_gstin"):
        cust_lines.append("GSTIN: " + _e(inv["customer_gstin"]))

    title = "TAX INVOICE" if s.get("gstin") else "INVOICE"
    bank = (f"<div class=label>Bank details</div><div class=small>{_e(s['bank_details'])}</div>"
            if s.get("bank_details") else "")
    terms = (f"<div class=label style='margin-top:8px'>Terms</div><div class=small>{_e(s['terms'])}</div>"
             if s.get("terms") else "")
    notes = (f"<div class=label style='margin-top:8px'>Notes</div><div class=small>{_e(inv['notes'])}</div>"
             if inv.get("notes") else "")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{_e(title)} {_e(inv['number'])}</title><style>{CSS}</style></head>
<body>
<div class="bar"><button onclick="window.print()">Print / Save as PDF</button></div>
<div class="sheet">
  <div class="top">
    <div class="biz"><h1>{_e(s.get('business_name'))}</h1>
      <div class="small">{'<br>'.join(x for x in biz_lines if x)}</div></div>
    <div class="title"><h2>{title}</h2>
      <div>Invoice No: <b>{_e(inv['number'])}</b></div>
      <div>Date: <b>{B.show_date(inv['date'])}</b></div>
      {f"<div>Place of supply: {_e(inv['place_of_supply'])}</div>" if inv.get('place_of_supply') else ''}
    </div>
  </div>
  <div class="parties">
    <div><div class="label">Bill to</div>{'<br>'.join(x for x in cust_lines if x)}</div>
  </div>
  <table>
    <thead><tr><th>#</th><th>Description</th><th>HSN/SAC</th><th class=r>Qty</th><th class=r>Rate</th>
      <th class=r>Disc</th><th class=r>Taxable</th><th class=r>GST</th><th class=r>Tax</th>
      <th class=r>Amount</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <div class="bottom">
    <div style="flex:1">
      <table class="small"><thead><tr><th>GST rate</th><th class=r>Taxable</th>{gst_head}</tr></thead>
        <tbody>{gst_rows}</tbody></table>
      <div class="words">{B.amount_in_words(inv['total'])}</div>
      <div style="margin-top:10px">{bank}{terms}{notes}</div>
    </div>
    <div style="width:280px"><table class="totals">{totals}</table>
      <div class="sign">For <b>{_e(s.get('business_name'))}</b><br><br><br>Authorised signatory</div>
    </div>
  </div>
</div>
</body></html>"""


def open_invoice(settings, inv, lines):
    folder = data_dir() / "prints"
    folder.mkdir(exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", inv["number"]) or f"invoice_{inv['id']}"
    path = folder / f"{safe}.html"
    path.write_text(render_invoice(settings, inv, lines), encoding="utf-8")
    webbrowser.open(path.as_uri())
    return path

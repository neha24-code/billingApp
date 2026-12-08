"""PDF and Excel files without extra libraries.

PDF:   the printable invoice page is printed by Microsoft Edge (or Chrome) in headless mode,
       which every Windows 10/11 PC already has.
Excel: a small .xlsx writer (an .xlsx file is a zip of XML parts).
"""

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from . import billing as B
from .db import data_dir
from .printing import render_invoice

# ================================================================== PDF

BROWSERS = [
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
]


def find_browser():
    for p in BROWSERS:
        path = Path(os.path.expandvars(p))
        if path.is_file():
            return path
    for name in ("msedge", "chrome", "chromium", "google-chrome"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def safe_name(text, fallback="invoice"):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text or "")).strip("_") or fallback


def html_to_pdf(html_text, pdf_path):
    """Write html_text as an A4 PDF at pdf_path. Raises RuntimeError with a plain message."""
    browser = find_browser()
    if not browser:
        raise RuntimeError("Saving a PDF needs Microsoft Edge or Google Chrome, and neither was "
                           "found. Use View / print and choose 'Save as PDF' instead.")
    pdf_path = Path(pdf_path)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="billbook_") as tmp:
        page = Path(tmp) / "invoice.html"
        page.write_text(html_text, encoding="utf-8")
        out = Path(tmp) / "out.pdf"
        cmd = [str(browser), "--headless", "--disable-gpu", "--no-first-run",
               "--no-pdf-header-footer", "--print-to-pdf-no-header",
               f"--user-data-dir={Path(tmp) / 'profile'}", f"--print-to-pdf={out}", page.as_uri()]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(cmd, capture_output=True, timeout=60, creationflags=flags)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"The browser could not make the PDF: {e}") from e
        if not out.is_file() or out.stat().st_size == 0:
            raise RuntimeError("The browser did not produce a PDF.")
        shutil.copyfile(out, pdf_path)
    return pdf_path


def invoice_pdf(settings, inv, lines, pdf_path):
    return html_to_pdf(render_invoice(settings, inv, lines), pdf_path)


def saved_copy_path(inv):
    """Where the automatic PDF copy of an invoice is kept: Documents\\BillBook\\Invoices\\YYYY-MM."""
    month = str(inv.get("date") or "")[:7] or "undated"
    return data_dir() / "Invoices" / month / f"{safe_name(inv['number'])}.pdf"


# ================================================================ Excel

def _col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


_BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
# style ids (see STYLES): 0 normal, 1 bold, 2 money, 3 bold money, 4 header, 5 title, 6 wrap
NORMAL, BOLD, MONEY, BOLD_MONEY, HEADER, TITLE, WRAP = range(7)

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##,##0.00"/></numFmts>
<fonts count="4">
 <font><sz val="11"/><name val="Calibri"/></font>
 <font><b/><sz val="11"/><name val="Calibri"/></font>
 <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
 <font><b/><sz val="16"/><name val="Calibri"/></font>
</fonts>
<fills count="3">
 <fill><patternFill patternType="none"/></fill>
 <fill><patternFill patternType="gray125"/></fill>
 <fill><patternFill patternType="solid"><fgColor rgb="FF0F766E"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7">
 <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
 <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
 <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
 <xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
 <xf numFmtId="0" fontId="2" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
 <xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
 <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


class Sheet:
    """Rows of cells. A cell is a value, or (value, style). Numbers in money columns get MONEY."""

    def __init__(self, name, widths=None, money_cols=(), freeze_header=False):
        self.name = re.sub(r"[\[\]:*?/\\]", "-", name)[:31] or "Sheet"
        self.widths = widths or []
        self.money_cols = set(money_cols)  # 0-based column numbers
        self.freeze_header = freeze_header
        self.rows = []

    def add(self, *cells, style=None):
        self.rows.append([(c, style) if style is not None and not isinstance(c, tuple) else c
                          for c in cells])

    def header(self, *titles):
        self.add(*titles, style=HEADER)

    def blank(self):
        self.rows.append([])

    def _cell(self, ref, value, style, col):
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        if isinstance(value, (int, float)):
            if style is None:
                style = MONEY if col in self.money_cols else NORMAL
            return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
        if value is None or value == "":
            return f'<c r="{ref}" s="{style}"/>' if style else ""
        text = escape(_BAD_XML.sub("", str(value)))
        return (f'<c r="{ref}" t="inlineStr" s="{style or 0}"><is><t xml:space="preserve">'
                f"{text}</t></is></c>")

    def xml(self):
        out = []
        for r, row in enumerate(self.rows, 1):
            cells = []
            for c, cell in enumerate(row):
                value, style = cell if isinstance(cell, tuple) else (cell, None)
                cells.append(self._cell(f"{_col(c + 1)}{r}", value, style, c))
            out.append(f'<row r="{r}">{"".join(cells)}</row>')
        cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
                       for i, w in enumerate(self.widths, 1))
        pane = ('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
                'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                if self.freeze_header else "")
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"{pane}{'<cols>' + cols + '</cols>' if cols else ''}"
                f"<sheetData>{''.join(out)}</sheetData>"
                '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
                "</worksheet>")


def write_xlsx(path, sheets):
    names, seen = [], set()
    for s in sheets:  # sheet names must be unique
        name, i = s.name, 2
        while name.lower() in seen:
            name = f"{s.name[:28]} {i}"
            i += 1
        seen.add(name.lower())
        names.append(name)
    n = len(sheets)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                    for i in range(1, n + 1)) + "</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            "</Relationships>")
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{escape(nm, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                    for i, nm in enumerate(names, 1)) + "</sheets></workbook>")
    wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                         for i in range(1, n + 1))
               + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
               "</Relationships>")
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            "<dc:creator>BillBook</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
            "</cp:coreProperties>")
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/styles.xml", STYLES)
        for i, s in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", s.xml())
    os.replace(tmp, path)
    return path


# ----------------------------------------------------- invoice layouts

def invoice_sheet(settings, inv, lines):
    """One invoice laid out like the printed bill."""
    calc = B.compute_lines(lines, inv["interstate"])
    sh = Sheet(inv["number"], widths=[5, 38, 11, 9, 7, 12, 8, 14, 8, 12, 14], money_cols={5, 7, 9, 10})
    sh.add((settings.get("business_name") or "", TITLE))
    for part in (settings.get("address"), " · ".join(x for x in (settings.get("phone"),
                                                                 settings.get("email")) if x)):
        if part:
            sh.add("", str(part).replace("\n", ", "))
    if settings.get("gstin"):
        sh.add("", f"GSTIN: {settings['gstin']}" +
               (f"   State: {settings['state']}" if settings.get("state") else ""))
    sh.blank()
    sh.add(("TAX INVOICE" if settings.get("gstin") else "INVOICE", BOLD))
    sh.add("", ("Invoice No", BOLD), inv["number"])
    sh.add("", ("Date", BOLD), B.show_date(inv["date"]))
    if inv.get("place_of_supply"):
        sh.add("", ("Place of supply", BOLD), inv["place_of_supply"])
    sh.blank()
    sh.add("", ("Bill to", BOLD))
    sh.add("", (inv["customer_name"], BOLD))
    for label, key in (("", "customer_address"), ("Phone: ", "customer_phone"),
                       ("GSTIN: ", "customer_gstin")):
        if inv.get(key):
            sh.add("", label + str(inv[key]).replace("\n", ", "))
    sh.blank()
    sh.header("#", "Description", "HSN/SAC", "Qty", "Unit", "Rate", "Disc %", "Taxable",
              "GST %", "Tax", "Amount")
    for i, ln in enumerate(calc["lines"], 1):
        sh.add(i, ln["description"], ln.get("hsn") or "", ln["qty"], ln.get("unit") or "",
               ln["rate"], (ln["discount_pct"], NORMAL), ln["taxable"], (ln["gst_rate"], NORMAL),
               ln["tax"], ln["amount"])
    sh.blank()

    def total(label, value, bold=False):
        sh.add(*[""] * 9, (label, BOLD if bold else NORMAL), (value, BOLD_MONEY if bold else MONEY))

    total("Taxable value", inv["taxable"])
    if inv["interstate"]:
        total("IGST", inv["igst"])
    else:
        total("CGST", inv["cgst"])
        total("SGST", inv["sgst"])
    if inv["round_off"]:
        total("Round off", inv["round_off"])
    total("Total (₹)", inv["total"], bold=True)
    if "received" in inv:
        total("Received", B.r2(inv["received"]))
        total("Balance", inv["balance"], bold=True)
    sh.blank()
    sh.add("", (B.amount_in_words(inv["total"]), BOLD))
    for label, text in (("Bank details", settings.get("bank_details")),
                        ("Terms", settings.get("terms")), ("Notes", inv.get("notes"))):
        if text:
            sh.blank()
            sh.add("", (label, BOLD))
            sh.add("", (str(text), WRAP))
    return sh


REGISTER_HEAD = ["Invoice No", "Date", "Customer", "Customer GSTIN", "Place of supply",
                 "Taxable", "CGST", "SGST", "IGST", "Round off", "Total", "Received", "Balance",
                 "Status"]


def register_sheets(invoices, lines_by_invoice):
    """Sales register + every bill line, for a list of invoices."""
    reg = Sheet("Invoices", widths=[13, 11, 30, 18, 18, 14, 12, 12, 12, 10, 14, 14, 14, 10],
                money_cols=range(5, 13), freeze_header=True)
    reg.header(*REGISTER_HEAD)
    sums = [0.0] * 8
    for r in invoices:
        vals = [r["taxable"], r["cgst"], r["sgst"], r["igst"], r["round_off"], r["total"],
                B.r2(r["received"]), r["balance"]]
        sums = [a + b for a, b in zip(sums, vals)]
        reg.add(r["number"], B.show_date(r["date"]), r["customer_name"], r["customer_gstin"] or "",
                r["place_of_supply"] or "", *vals, r["status"])
    reg.add(("Total", BOLD), "", f"{len(invoices)} invoices", "", "",
            *[(B.r2(v), BOLD_MONEY) for v in sums])

    det = Sheet("Bill lines", widths=[13, 11, 28, 34, 11, 9, 7, 12, 8, 14, 8, 12, 14],
                money_cols={7, 9, 11, 12}, freeze_header=True)
    det.header("Invoice No", "Date", "Customer", "Description", "HSN/SAC", "Qty", "Unit", "Rate",
               "Disc %", "Taxable", "GST %", "Tax", "Amount")
    for r in invoices:
        calc = B.compute_lines(lines_by_invoice.get(r["id"], []), r["interstate"])
        for ln in calc["lines"]:
            det.add(r["number"], B.show_date(r["date"]), r["customer_name"], ln["description"],
                    ln.get("hsn") or "", ln["qty"], ln.get("unit") or "", ln["rate"],
                    (ln["discount_pct"], NORMAL), ln["taxable"], (ln["gst_rate"], NORMAL),
                    ln["tax"], ln["amount"])
    return [reg, det]


def expenses_sheet(rows):
    sh = Sheet("Expenses", widths=[11, 20, 44, 14, 14], money_cols={4}, freeze_header=True)
    sh.header("Date", "Category", "Description", "Paid by", "Amount")
    for r in rows:
        sh.add(B.show_date(r["date"]), r["category"], r["description"], r["mode"], r["amount"])
    sh.add(("Total", BOLD), "", f"{len(rows)} entries", "",
           (B.r2(sum(r["amount"] for r in rows)), BOLD_MONEY))
    return sh

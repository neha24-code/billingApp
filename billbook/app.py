"""BillBook desktop UI (Tkinter)."""

import csv
import os
import sqlite3
import threading
import tkinter as tk
from pathlib import Path
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

from . import __version__
from . import billing as B
from . import export as X
from .db import DB, data_dir
from .printing import open_invoice
from .theme import FONT, MONO, THEMES, apply_style, get_theme, text_widget_colors

STATES = [
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar",
    "Chandigarh", "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka",
    "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
    "Mizoram", "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
GST_RATES = ["0", "3", "5", "12", "18", "28", "40"]
UNITS = ["Nos", "Pcs", "Kg", "g", "Ltr", "m", "Box", "Set", "Pair", "Coil", "Hr", "Job"]
PAY_MODES = ["Cash", "UPI", "Bank transfer", "Cheque", "Card"]
EXPENSE_CATEGORIES = ["Rent", "Salary", "Electricity", "Fuel / Travel", "Supplies", "Repairs",
                      "Phone / Internet", "Professional fees", "Other"]
STATUS_MARK = {"Paid": "● Paid", "Partial": "◐ Partial", "Unpaid": "○ Unpaid"}

NAV = [  # key, label, shortcut
    ("dashboard", "Dashboard", "Ctrl+D"),
    ("new", "New invoice", "Ctrl+N"),
    ("invoices", "Invoices", "Ctrl+I"),
    ("customers", "Customers", ""),
    ("items", "Items", ""),
    ("expenses", "Expenses", "Ctrl+E"),
    ("settings", "Settings", ""),
]


# ================================================================ helpers

def card(parent, t, **kw):
    return tk.Frame(parent, bg=t["surface"], highlightbackground=t["border"],
                    highlightcolor=t["border"], highlightthickness=1, **kw)


def labeled(parent, text, make, style="Card"):
    """A small label above an input, as in the design mockups."""
    box = ttk.Frame(parent, style=f"{style}.TFrame" if style else "TFrame")
    ttk.Label(box, text=text, style="CardMuted.TLabel" if style == "Card" else "Muted.TLabel").pack(anchor="w")
    widget = make(box)
    widget.pack(fill="x", pady=(2, 0))
    return box, widget


def make_tree(parent, t, cols, height=12):
    frame = tk.Frame(parent, bg=t["surface"])
    tree = ttk.Treeview(frame, columns=[c[0] for c in cols], show="headings", height=height,
                        selectmode="browse")
    for key, head, width, anchor in cols:
        tree.heading(key, text=head, anchor=anchor)
        tree.column(key, width=width, minwidth=40, anchor=anchor, stretch=(anchor == "w"))
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    tree.tag_configure("Paid", foreground=t["paid"])
    tree.tag_configure("Partial", foreground=t["accent"])
    tree.tag_configure("Unpaid", foreground=t["due"])
    return frame, tree


def selected_id(tree):
    sel = tree.selection()
    return int(sel[0]) if sel else None


def plain(x):
    """Number as an editable string: 450.0 -> '450', 12.5 -> '12.5'."""
    return B.fmt_num(x)


def date_range(from_var, to_var):
    return B.parse_date(from_var.get()), B.parse_date(to_var.get())


def export_csv(parent, default_name, headers, rows):
    path = filedialog.asksaveasfilename(parent=parent, title="Export CSV", defaultextension=".csv",
                                        initialfile=default_name,
                                        filetypes=[("CSV (opens in Excel)", "*.csv")])
    if not path:
        return
    try:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)
    except OSError as e:
        messagebox.showerror("Export failed", str(e), parent=parent)
        return
    messagebox.showinfo("Exported", f"Saved {len(rows)} rows to\n{path}", parent=parent)


def ask_save(parent, title, default_name, kind):
    types = {"pdf": [("PDF document", "*.pdf")], "xlsx": [("Excel workbook", "*.xlsx")]}[kind]
    return filedialog.asksaveasfilename(parent=parent, title=title, initialfile=default_name,
                                        defaultextension="." + kind, filetypes=types)


def offer_open(parent, path, what="file"):
    if messagebox.askyesno("Saved", f"Saved the {what} to\n{path}\n\nOpen it now?", parent=parent):
        try:
            os.startfile(path)
        except OSError as e:
            messagebox.showerror("Could not open", str(e), parent=parent)


def export_excel(parent, default_name, sheets, what="Excel file"):
    path = ask_save(parent, "Save as Excel", default_name, "xlsx")
    if not path:
        return
    try:
        X.write_xlsx(path, sheets)
    except OSError as e:
        messagebox.showerror("Export failed", f"{e}\n\nIf the file is open in Excel, close it "
                                              "and try again.", parent=parent)
        return
    offer_open(parent, path, what)


class busy:
    """Hourglass cursor while a slow job runs."""

    def __init__(self, widget):
        self.w = widget.winfo_toplevel()

    def __enter__(self):
        self.w.config(cursor="watch")
        self.w.update_idletasks()

    def __exit__(self, *exc):
        self.w.config(cursor="")


class Page(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(28, 22))
        self.app = app
        self.db = app.db
        self.t = app.t

    def header(self, title, subtitle=""):
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 16))
        left = ttk.Frame(bar)
        left.pack(side="left")
        self.title_label = ttk.Label(left, text=title, style="H1.TLabel")
        self.title_label.pack(anchor="w")
        self.subtitle_label = ttk.Label(left, text=subtitle, style="Muted.TLabel")
        if subtitle:
            self.subtitle_label.pack(anchor="w")
        return bar

    def refresh(self):
        pass


# ============================================================== dashboard

class DashboardPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        bar = self.header("Good morning", "")
        self.subtitle_label.pack(anchor="w")
        ttk.Button(bar, text="+ New invoice", style="Accent.TButton",
                   command=lambda: app.show("new")).pack(side="right")

        stats = ttk.Frame(self)
        stats.pack(fill="x", pady=(0, 18))
        self.stats = {}
        specs = [("sales", "Sales this month", t["text"]),
                 ("received", "Received this month", t["paid"]),
                 ("expenses", "Expenses this month", t["text"]),
                 ("outstanding", "Outstanding (all time)", t["due"])]
        for i, (key, label, color) in enumerate(specs):
            c = card(stats, t)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 14, 0))
            stats.columnconfigure(i, weight=1, uniform="stat")
            tk.Label(c, text=label, bg=t["surface"], fg=t["muted"], font=(FONT, 10)).pack(
                anchor="w", padx=16, pady=(14, 2))
            value = tk.Label(c, text="", bg=t["surface"], fg=color, font=(MONO, 17, "bold"))
            value.pack(anchor="w", padx=16)
            note = tk.Label(c, text="", bg=t["surface"], fg=t["muted"], font=(FONT, 9))
            note.pack(anchor="w", padx=16, pady=(2, 14))
            self.stats[key] = (value, note)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        right = ttk.Frame(body, width=300)
        right.pack(side="right", fill="y", padx=(18, 0))
        right.pack_propagate(False)
        left = card(body, t)
        left.pack(side="left", fill="both", expand=True)

        head = tk.Frame(left, bg=t["surface"])
        head.pack(fill="x", padx=16, pady=(14, 8))
        tk.Label(head, text="Recent invoices", bg=t["surface"], fg=t["text"],
                 font=(FONT, 12, "bold")).pack(side="left")
        self._link(head, "Open register", lambda: app.show("invoices")).pack(side="right")
        tf, self.recent = make_tree(left, t, [
            ("no", "Invoice", 100, "w"), ("date", "Date", 90, "w"), ("cust", "Customer", 200, "w"),
            ("total", "Total", 110, "e"), ("status", "Status", 100, "w")], height=10)
        tf.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.recent.bind("<Double-1>", lambda e: self._open_recent())

        dues = card(right, t)
        dues.pack(fill="x")
        tk.Label(dues, text="Who owes you", bg=t["surface"], fg=t["text"],
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(14, 6))
        self.dues_box = tk.Frame(dues, bg=t["surface"])
        self.dues_box.pack(fill="x", padx=16, pady=(0, 14))

        quick = tk.Frame(right, bg=t["accent_soft"])
        quick.pack(fill="x", pady=(16, 0))
        tk.Label(quick, text="Quick actions", bg=t["accent_soft"], fg=t["text"],
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(14, 6))
        for text, cmd in (("Record a payment", lambda: app.show("invoices")),
                          ("Add an expense", lambda: app.show("expenses")),
                          ("Export this month (Excel)", self._export_month),
                          ("Back up data now", app.backup)):
            self._link(quick, text, cmd, bg=t["accent_soft"]).pack(anchor="w", padx=16, pady=3)
        tk.Frame(quick, bg=t["accent_soft"], height=10).pack()

    def _link(self, parent, text, command, bg=None):
        t = self.t
        lbl = tk.Label(parent, text=text, bg=bg or t["surface"], fg=t["accent"],
                       font=(FONT, 10, "underline"), cursor="hand2", takefocus=1)
        lbl.bind("<Button-1>", lambda e: command())
        lbl.bind("<Return>", lambda e: command())
        return lbl

    def _month(self):
        today = date.today()
        start = today.replace(day=1)
        nxt = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
        return start.isoformat(), date.fromordinal(nxt.toordinal() - 1).isoformat()

    def _export_month(self):
        start, end = self._month()
        self.app.pages["invoices"].export_excel(start, end)

    def _open_recent(self):
        iid = selected_id(self.recent)
        if iid:
            self.app.print_invoice(iid)

    def refresh(self):
        hour = datetime.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
        self.title_label.config(text=greeting)
        name = self.db.settings().get("business_name", "")
        self.subtitle_label.config(text=f"{date.today():%A, %d %B %Y}  ·  {name}")

        start, end = self._month()
        s = self.db.summary(start, end)
        self.stats["sales"][0].config(text=f"₹ {B.fmt_money(s['sales'])}")
        self.stats["sales"][1].config(text=f"{s['invoice_count']} invoices")
        self.stats["received"][0].config(text=f"₹ {B.fmt_money(s['received'])}")
        self.stats["received"][1].config(text="Payments recorded this month")
        self.stats["expenses"][0].config(text=f"₹ {B.fmt_money(s['expenses'])}")
        self.stats["expenses"][1].config(text="From the expense book")
        self.stats["outstanding"][0].config(text=f"₹ {B.fmt_money(s['outstanding'])}")
        self.stats["outstanding"][1].config(text="Billed but not yet received")

        self.recent.delete(*self.recent.get_children())
        for r in self.db.invoices()[:12]:
            self.recent.insert("", "end", iid=str(r["id"]), tags=(r["status"],), values=(
                r["number"], B.show_date(r["date"]), r["customer_name"], B.fmt_money(r["total"]),
                STATUS_MARK[r["status"]]))

        for w in self.dues_box.winfo_children():
            w.destroy()
        t = self.t
        owing = sorted((c for c in self.db.customers() if c["balance"] > 0.005),
                       key=lambda c: -c["balance"])[:6]
        if not owing:
            tk.Label(self.dues_box, text="Nobody owes you anything.", bg=t["surface"],
                     fg=t["muted"]).pack(anchor="w")
        for c in owing:
            row = tk.Frame(self.dues_box, bg=t["surface"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=c["name"], bg=t["surface"], fg=t["text"]).pack(side="left")
            tk.Label(row, text=f"₹ {B.fmt_money(c['balance'])}", bg=t["surface"], fg=t["due"],
                     font=(MONO, 10, "bold")).pack(side="right")


# ========================================================= invoice editor

class InvoiceEditorPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        self.editing_id = None
        self._loaded_copy = None
        self.lines = []
        self.v = {k: tk.StringVar() for k in
                  ("number", "date", "customer", "phone", "gstin", "address", "state")}
        self.lv = {k: tk.StringVar() for k in ("item", "hsn", "qty", "unit", "rate", "disc", "gst")}
        self.interstate = tk.BooleanVar()

        aside = ttk.Frame(self, width=310)
        aside.pack(side="right", fill="y", padx=(22, 0))
        aside.pack_propagate(False)
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)

        # --- title row
        top = ttk.Frame(main)
        top.pack(fill="x", pady=(0, 14))
        self.title_label = ttk.Label(top, text="New invoice", style="H1.TLabel")
        self.title_label.pack(side="left")
        ttk.Label(top, textvariable=self.v["number"], style="Number.TLabel").pack(
            side="left", padx=12, pady=(8, 0))

        # --- details card
        det = card(main, t)
        det.pack(fill="x")
        grid = ttk.Frame(det, style="Card.TFrame")
        grid.pack(fill="x", padx=16, pady=14)
        for c in range(4):
            grid.columnconfigure(c, weight=1, uniform="det")

        def place(widget_box, r, c, span=1):
            widget_box.grid(row=r, column=c, columnspan=span, sticky="ew", padx=6, pady=5)

        b, _ = labeled(grid, "Invoice no", lambda p: ttk.Entry(p, textvariable=self.v["number"]))
        place(b, 0, 0)
        b, _ = labeled(grid, "Date (DD-MM-YYYY)", lambda p: ttk.Entry(p, textvariable=self.v["date"]))
        place(b, 0, 1)
        b, self.cust_combo = labeled(grid, "Customer (pick or type a new name)",
                                     lambda p: ttk.Combobox(p, textvariable=self.v["customer"]))
        place(b, 0, 2, 2)
        self.cust_combo.bind("<<ComboboxSelected>>", lambda e: self.fill_customer(force=True))
        self.cust_combo.bind("<FocusOut>", lambda e: self.fill_customer(force=False))
        b, _ = labeled(grid, "GSTIN", lambda p: ttk.Entry(p, textvariable=self.v["gstin"]))
        place(b, 1, 0)
        b, _ = labeled(grid, "Phone", lambda p: ttk.Entry(p, textvariable=self.v["phone"]))
        place(b, 1, 1)
        b, st = labeled(grid, "Place of supply (state)",
                        lambda p: ttk.Combobox(p, textvariable=self.v["state"], values=STATES))
        place(b, 1, 2, 2)
        st.bind("<<ComboboxSelected>>", lambda e: self.auto_interstate())
        st.bind("<FocusOut>", lambda e: self.auto_interstate())
        b, _ = labeled(grid, "Billing address", lambda p: ttk.Entry(p, textvariable=self.v["address"]))
        place(b, 2, 0, 4)
        ttk.Checkbutton(grid, text="Inter-state supply (charge IGST)", variable=self.interstate,
                        style="Card.TCheckbutton", command=self.recalc).grid(
            row=3, column=0, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        self.gst_hint = ttk.Label(grid, text="", style="CardMuted.TLabel")
        self.gst_hint.grid(row=3, column=2, columnspan=2, sticky="w", padx=6, pady=(6, 0))

        # --- add line card
        add = card(main, t)
        add.pack(fill="x", pady=(14, 0))
        row = ttk.Frame(add, style="Card.TFrame")
        row.pack(fill="x", padx=16, pady=12)
        specs = [("item", "Item / description", 4, "combo"), ("hsn", "HSN/SAC", 2, "entry"),
                 ("qty", "Qty", 1, "entry"), ("unit", "Unit", 1, "unit"),
                 ("rate", "Rate", 2, "entry"), ("disc", "Disc %", 1, "entry"),
                 ("gst", "GST %", 1, "gst")]
        for col, (key, label, weight, kind) in enumerate(specs):
            row.columnconfigure(col, weight=weight, uniform="add")
            if kind == "combo":
                maker = lambda p, k=key: ttk.Combobox(p, textvariable=self.lv[k])
            elif kind == "unit":
                maker = lambda p, k=key: ttk.Combobox(p, textvariable=self.lv[k], values=UNITS)
            elif kind == "gst":
                maker = lambda p, k=key: ttk.Combobox(p, textvariable=self.lv[k], values=GST_RATES)
            else:
                maker = lambda p, k=key: ttk.Entry(p, textvariable=self.lv[k])
            b, w = labeled(row, label, maker)
            b.grid(row=0, column=col, sticky="ew", padx=4)
            w.bind("<Return>", lambda e: self.add_line())
            if key == "item":
                self.item_combo = w
                w.bind("<<ComboboxSelected>>", lambda e: self.fill_item(force=True))
                w.bind("<FocusOut>", lambda e: self.fill_item(force=False))
        ttk.Button(row, text="Add line", style="Accent.TButton", command=self.add_line).grid(
            row=0, column=len(specs), sticky="se", padx=(8, 0))

        # --- lines table
        lines_card = card(main, t)
        lines_card.pack(fill="both", expand=True, pady=(14, 0))
        tf, self.tree = make_tree(lines_card, t, [
            ("n", "#", 36, "center"), ("desc", "Description", 220, "w"), ("hsn", "HSN/SAC", 80, "w"),
            ("qty", "Qty", 80, "e"), ("rate", "Rate", 90, "e"), ("disc", "Disc", 55, "e"),
            ("gst", "GST", 55, "e"), ("taxable", "Taxable", 100, "e"), ("amount", "Amount", 105, "e")],
            height=7)
        tf.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree.bind("<Double-1>", lambda e: self.edit_line())
        self.tree.bind("<Delete>", lambda e: self.remove_line())
        lb = ttk.Frame(main)
        lb.pack(fill="x", pady=(8, 0))
        ttk.Button(lb, text="Edit line", command=self.edit_line).pack(side="left")
        ttk.Button(lb, text="Remove line", command=self.remove_line).pack(side="left", padx=8)
        ttk.Label(lb, text="Double-click a line to change it", style="Muted.TLabel").pack(side="left", padx=8)

        # --- aside: receipt strip
        self._build_receipt(aside)
        ttk.Label(aside, text="Notes on the bill", style="Muted.TLabel").pack(anchor="w", pady=(16, 2))
        self.notes = tk.Text(aside, height=4, **text_widget_colors(t))
        self.notes.pack(fill="x")
        ttk.Button(aside, text="Save and print   Ctrl+P", style="Accent.TButton",
                   command=lambda: self.save(print_after=True)).pack(fill="x", pady=(16, 0), ipady=4)
        ttk.Button(aside, text="Save only   Ctrl+S", command=self.save).pack(fill="x", pady=(8, 0))
        ttk.Button(aside, text="Clear / start a new bill", command=self.confirm_clear).pack(
            fill="x", pady=(8, 0))

        self.clear()

    def _build_receipt(self, parent):
        t = self.t
        paper = t["receipt"]
        wrap = tk.Frame(parent, bg=t["bg"])
        wrap.pack(fill="x")
        slip = tk.Frame(wrap, bg=paper, highlightthickness=1 if paper == t["surface"] else 0,
                        highlightbackground=t["border"])
        slip.pack(fill="x")
        tk.Label(slip, text="B I L L   S U M M A R Y", bg=paper, fg=t["muted"],
                 font=(MONO, 9)).pack(pady=(16, 6))
        self._dash(slip, paper)
        self.tot = {}
        body = tk.Frame(slip, bg=paper)
        body.pack(fill="x", padx=18, pady=6)
        for key, label in (("taxable", "Taxable value"), ("cgst", "CGST"), ("sgst", "SGST"),
                           ("igst", "IGST"), ("round_off", "Round off")):
            r = tk.Frame(body, bg=paper)
            tk.Label(r, text=label, bg=paper, fg=t["muted"]).pack(side="left")
            val = tk.Label(r, text="0.00", bg=paper, fg=t["text"], font=(MONO, 10))
            val.pack(side="right")
            self.tot[key] = (r, val)
        self._dash(slip, paper)
        tr = tk.Frame(slip, bg=paper)
        tr.pack(fill="x", padx=18, pady=(8, 2))
        tk.Label(tr, text="Total", bg=paper, fg=t["text"], font=(FONT, 11, "bold")).pack(side="left", anchor="s")
        self.total_lbl = tk.Label(tr, text="₹ 0.00", bg=paper, fg=t["due"], font=(MONO, 19, "bold"))
        self.total_lbl.pack(side="right")
        self.words_lbl = tk.Label(slip, text="", bg=paper, fg=t["muted"], font=(FONT, 9),
                                  wraplength=260, justify="left")
        self.words_lbl.pack(anchor="w", padx=18, pady=(4, 14))
        # torn edge
        edge = tk.Canvas(wrap, height=12, bg=t["bg"], highlightthickness=0)
        edge.pack(fill="x")

        def draw(event):
            edge.delete("all")
            pts, x = [0, 0], 0
            while x < event.width:
                pts += [x + 7, 11, x + 14, 0]
                x += 14
            edge.create_polygon(pts, fill=paper, outline="")
        edge.bind("<Configure>", draw)

    def _dash(self, parent, paper):
        c = tk.Canvas(parent, height=2, bg=paper, highlightthickness=0)
        c.pack(fill="x", padx=18)
        c.bind("<Configure>", lambda e: (c.delete("all"), c.create_line(
            0, 1, e.width, 1, fill=self.t["border"] if paper == self.t["surface"] else self.t["muted"],
            dash=(4, 3))))

    # ------------------------------------------------------------- data
    def refresh(self):
        self.cust_combo["values"] = [c["name"] for c in self.db.customers()]
        self.item_combo["values"] = [i["name"] for i in self.db.items()]
        self.recalc()

    def is_dirty(self):
        return bool(self.lines) or bool(self.v["customer"].get().strip())

    def confirm_clear(self):
        if self.is_dirty() and not messagebox.askyesno(
                "Clear this bill?", "Throw away what is on this bill and start a new one?", parent=self):
            return
        self.clear()

    def clear(self):
        self.editing_id = None
        self._loaded_copy = None
        self.lines = []
        for k in self.v:
            self.v[k].set("")
        self.v["number"].set(self.db.suggest_invoice_number())
        self.v["date"].set(B.today_str())
        self.interstate.set(False)
        self.notes.delete("1.0", "end")
        self.clear_line_inputs()
        self.title_label.config(text="New invoice")
        self.recalc()

    def clear_line_inputs(self):
        for k in self.lv:
            self.lv[k].set("")
        self.lv["qty"].set("1")
        self.lv["unit"].set("Nos")
        self.lv["disc"].set("0")
        self.lv["gst"].set("18")

    def load(self, invoice_id):
        inv, lines = self.db.invoice(invoice_id)
        if not inv:
            return
        self.editing_id = invoice_id
        self._loaded_copy = X.saved_copy_path(inv)
        self.v["number"].set(inv["number"])
        self.v["date"].set(B.show_date(inv["date"]))
        self.v["customer"].set(inv["customer_name"])
        self.v["phone"].set(inv["customer_phone"] or "")
        self.v["gstin"].set(inv["customer_gstin"] or "")
        self.v["address"].set(inv["customer_address"] or "")
        self.v["state"].set(inv["place_of_supply"] or "")
        self.interstate.set(bool(inv["interstate"]))
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", inv["notes"] or "")
        self.lines = [dict(description=l["description"], hsn=l["hsn"] or "", qty=l["qty"],
                           unit=l["unit"] or "", rate=l["rate"], discount_pct=l["discount_pct"],
                           gst_rate=l["gst_rate"]) for l in lines]
        self.clear_line_inputs()
        self.title_label.config(text="Edit invoice")
        self.recalc()

    def fill_customer(self, force):
        c = self.db.customer_by_name(self.v["customer"].get())
        if not c:
            return
        for key in ("phone", "gstin", "address", "state"):
            if force or not self.v[key].get().strip():
                self.v[key].set(c[key] or "")
        self.auto_interstate()

    def auto_interstate(self):
        mine = self.db.settings().get("state", "").strip().lower()
        theirs = self.v["state"].get().strip().lower()
        if mine and theirs:
            self.interstate.set(mine != theirs)
        self.recalc()

    def fill_item(self, force):
        it = self.db.item_by_name(self.lv["item"].get())
        if not it:
            return
        if force or not self.lv["rate"].get().strip():
            self.lv["hsn"].set(it["hsn"] or "")
            self.lv["unit"].set(it["unit"] or "Nos")
            self.lv["rate"].set(plain(it["rate"]))
            self.lv["gst"].set(plain(it["gst_rate"]))

    def add_line(self):
        try:
            desc = self.lv["item"].get().strip()
            if not desc:
                raise ValueError("Type an item or description first.")
            qty = B.to_number(self.lv["qty"].get(), "Qty")
            if qty <= 0:
                raise ValueError("Qty must be more than zero.")
            line = dict(description=desc, hsn=self.lv["hsn"].get().strip(), qty=qty,
                        unit=self.lv["unit"].get().strip(),
                        rate=B.to_number(self.lv["rate"].get(), "Rate"),
                        discount_pct=B.to_number(self.lv["disc"].get(), "Disc %", maximum=100),
                        gst_rate=B.to_number(self.lv["gst"].get(), "GST %", maximum=100))
        except ValueError as e:
            messagebox.showerror("Check the line", str(e), parent=self)
            return
        self.lines.append(line)
        self.clear_line_inputs()
        self.item_combo.focus_set()
        self.recalc()

    def _selected_index(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def edit_line(self):
        i = self._selected_index()
        if i is None:
            return
        ln = self.lines.pop(i)
        self.lv["item"].set(ln["description"])
        self.lv["hsn"].set(ln.get("hsn", ""))
        self.lv["qty"].set(plain(ln["qty"]))
        self.lv["unit"].set(ln.get("unit", ""))
        self.lv["rate"].set(plain(ln["rate"]))
        self.lv["disc"].set(plain(ln["discount_pct"]))
        self.lv["gst"].set(plain(ln["gst_rate"]))
        self.item_combo.focus_set()
        self.recalc()

    def remove_line(self):
        i = self._selected_index()
        if i is not None:
            del self.lines[i]
            self.recalc()

    def recalc(self):
        calc = B.compute_lines(self.lines, self.interstate.get())
        self.tree.delete(*self.tree.get_children())
        for i, ln in enumerate(calc["lines"]):
            self.tree.insert("", "end", iid=str(i), values=(
                i + 1, ln["description"], ln.get("hsn", ""),
                f"{B.fmt_num(ln['qty'])} {ln.get('unit', '')}".strip(), B.fmt_money(ln["rate"]),
                f"{B.fmt_num(ln['discount_pct'])}%", f"{B.fmt_num(ln['gst_rate'])}%",
                B.fmt_money(ln["taxable"]), B.fmt_money(ln["amount"])))
        inter = self.interstate.get()
        show = {"taxable": True, "cgst": not inter, "sgst": not inter, "igst": inter,
                "round_off": bool(calc["round_off"])}
        for key, (row, val) in self.tot.items():
            row.pack_forget()
        for key in ("taxable", "cgst", "sgst", "igst", "round_off"):
            row, val = self.tot[key]
            val.config(text=B.fmt_money(calc[key]))
            if show[key]:
                row.pack(fill="x", pady=2)
        self.total_lbl.config(text=f"₹ {B.fmt_money(calc['total'])}")
        self.words_lbl.config(text=B.amount_in_words(calc["total"]) if self.lines else "")
        self.gst_hint.config(text="GST charged as IGST." if inter
                             else "GST split equally into CGST + SGST.")

    def save(self, print_after=False):
        name = self.v["customer"].get().strip()
        try:
            number = self.v["number"].get().strip()
            if not number:
                raise ValueError("Invoice number is required.")
            when = B.parse_date(self.v["date"].get())
            if not name:
                raise ValueError("Customer name is required.")
            if not self.lines:
                raise ValueError("Add at least one line to the bill.")
        except ValueError as e:
            messagebox.showerror("Can't save yet", str(e), parent=self)
            return

        cust = self.db.customer_by_name(name)
        if cust:
            cid = cust["id"]
        else:
            cid = self.db.save_customer(dict(name=name, phone=self.v["phone"].get(),
                                             gstin=self.v["gstin"].get(),
                                             address=self.v["address"].get(),
                                             state=self.v["state"].get()))
        header = dict(number=number, date=when, customer_id=cid, customer_name=name,
                      customer_address=self.v["address"].get().strip(),
                      customer_gstin=self.v["gstin"].get().strip().upper(),
                      customer_phone=self.v["phone"].get().strip(),
                      place_of_supply=self.v["state"].get().strip(),
                      interstate=self.interstate.get(),
                      notes=self.notes.get("1.0", "end").strip())
        try:
            inv_id = self.db.save_invoice(header, self.lines, self.editing_id)
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate number",
                                 f"Invoice number {number} is already used. Pick another.", parent=self)
            return
        was_edit = self.editing_id is not None
        if was_edit and self._loaded_copy and self._loaded_copy != X.saved_copy_path(
                self.db.invoice(inv_id)[0]):
            try:  # number or date changed: drop the copy filed under the old name
                self._loaded_copy.unlink(missing_ok=True)
            except OSError:
                pass
        self.app.keep_pdf_copy(inv_id)
        self.clear()
        self.refresh()
        if print_after:
            self.app.print_invoice(inv_id)
        else:
            messagebox.showinfo("Saved", f"Invoice {number} {'updated' if was_edit else 'saved'}.",
                                parent=self)


# ========================================================= invoice register

class InvoicesPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        self.header("Invoice register", "Every bill, with what has been received against it")
        fy_start, fy_end = B.financial_year()
        self.from_v = tk.StringVar(value=fy_start.strftime("%d-%m-%Y"))
        self.to_v = tk.StringVar(value=fy_end.strftime("%d-%m-%Y"))
        self.search_v = tk.StringVar()
        self.status_v = tk.StringVar(value="All")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 12))
        for label, var, width in (("From", self.from_v, 12), ("To", self.to_v, 12),
                                  ("Search bill no, customer or GSTIN", self.search_v, 32)):
            b, w = labeled(bar, label, lambda p, v=var, wd=width: ttk.Entry(p, textvariable=v, width=wd),
                           style=None)
            b.pack(side="left", padx=(0, 10))
            w.bind("<Return>", lambda e: self.refresh())
        self.search_v.trace_add("write", lambda *a: self.refresh())
        seg = ttk.Frame(bar)
        seg.pack(side="left", padx=(4, 0), anchor="s")
        for s in ("All", "Unpaid", "Partial", "Paid", "Outstanding"):
            ttk.Radiobutton(seg, text=s, value=s, variable=self.status_v, style="Seg.Toolbutton",
                            command=self.refresh).pack(side="left")
        ttk.Button(bar, text="Show", command=self.refresh).pack(side="left", anchor="s", padx=(10, 0))

        tools = ttk.Frame(self)
        tools.pack(fill="x", pady=(0, 12))
        ttk.Label(tools, text="Download the invoices listed below:", style="Muted.TLabel").pack(
            side="left", padx=(0, 10))
        ttk.Button(tools, text="Export Excel", style="Accent.TButton",
                   command=self.export_excel).pack(side="left")
        ttk.Button(tools, text="All as PDFs", command=self.export_pdfs).pack(side="left", padx=8)
        ttk.Button(tools, text="CSV", command=self.export).pack(side="left")

        # action bar (packed before the table so it stays at the bottom)
        act = tk.Frame(self, bg=t["bar"])
        act.pack(side="bottom", fill="x", pady=(12, 0))
        self.sel_lbl = tk.Label(act, text="Select an invoice", bg=t["bar"], fg=t["bar_fg"],
                                font=(FONT, 10), anchor="w")
        for text, cmd, primary, danger in (("Delete", self.delete, False, True),
                                           ("Payments", self.history, False, False),
                                           ("Edit", self.edit, False, False),
                                           ("Excel", self.save_excel, False, False),
                                           ("PDF", self.save_pdf, False, False),
                                           ("View / print", self.view, False, False),
                                           ("Record payment", self.pay, True, False)):
            tk.Button(act, text=text, command=cmd, relief="flat", bd=0, cursor="hand2",
                      font=(FONT, 10, "bold" if primary else "normal"), padx=11, pady=6,
                      bg=t["accent_soft"] if primary else t["bar"],
                      fg=t["text"] if primary else (t["danger"] if danger else t["bar_fg"]),
                      activebackground=t["accent"], activeforeground=t["accent_fg"],
                      highlightthickness=1, highlightbackground=t["muted"]).pack(
                side="right", padx=(0, 6), pady=8)
        # packed after the buttons so it is the part that shrinks on a narrow window
        self.sel_lbl.pack(side="left", padx=16, pady=10, fill="x", expand=True)

        table = card(self, t)
        table.pack(fill="both", expand=True)
        tf, self.tree = make_tree(table, t, [
            ("no", "Invoice", 95, "w"), ("date", "Date", 88, "w"), ("cust", "Customer", 190, "w"),
            ("taxable", "Taxable", 100, "e"), ("gst", "GST", 90, "e"), ("total", "Total", 105, "e"),
            ("rec", "Received", 105, "e"), ("bal", "Balance", 100, "e"), ("status", "Status", 95, "w")])
        tf.pack(fill="both", expand=True)
        self.foot = tk.Label(table, text="", bg=t["heading"], fg=t["text"], anchor="w",
                             font=(FONT, 10), padx=14, pady=8)
        self.foot.pack(fill="x", side="bottom")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Double-1>", lambda e: self.view())

    def _rows(self, start=None, end=None):
        if start is None:
            start, end = date_range(self.from_v, self.to_v)
        return self.db.invoices(start, end, self.search_v.get(), self.status_v.get())

    def refresh(self):
        try:
            rows = self._rows()
        except ValueError as e:
            self.foot.config(text=str(e))
            return
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        tot = rec = 0.0
        for r in rows:
            tax = r["cgst"] + r["sgst"] + r["igst"]
            self.tree.insert("", "end", iid=str(r["id"]), tags=(r["status"],), values=(
                r["number"], B.show_date(r["date"]), r["customer_name"], B.fmt_money(r["taxable"]),
                B.fmt_money(tax), B.fmt_money(r["total"]), B.fmt_money(r["received"]),
                B.fmt_money(r["balance"]), STATUS_MARK[r["status"]]))
            tot += r["total"]
            rec += r["received"]
        if keep and self.tree.exists(keep[0]):
            self.tree.selection_set(keep)
        self.foot.config(text=f"{len(rows)} invoices      Total ₹ {B.fmt_money(tot)}      "
                              f"Received ₹ {B.fmt_money(rec)}      "
                              f"Balance ₹ {B.fmt_money(tot - rec)}")
        self._on_select()

    def _on_select(self):
        iid = selected_id(self.tree)
        if not iid:
            self.sel_lbl.config(text="Select an invoice")
            return
        vals = self.tree.item(str(iid), "values")
        self.sel_lbl.config(text=f"{vals[0]}  ·  {vals[2]}  ·  due ₹ {vals[7]}")

    def _need(self):
        iid = selected_id(self.tree)
        if not iid:
            messagebox.showinfo("Pick an invoice", "Select an invoice in the list first.", parent=self)
        return iid

    def view(self):
        iid = self._need()
        if iid:
            self.app.print_invoice(iid)

    def edit(self):
        iid = self._need()
        if not iid:
            return
        editor = self.app.pages["new"]
        if editor.is_dirty() and editor.editing_id != iid and not messagebox.askyesno(
                "Replace the open bill?", "The New invoice screen has unsaved work. Replace it?",
                parent=self):
            return
        editor.load(iid)
        self.app.show("new")

    def pay(self):
        iid = self._need()
        if iid:
            PaymentDialog(self.app, iid)
            self.app.refresh_current()

    def history(self):
        iid = self._need()
        if iid:
            PaymentHistory(self.app, iid)
            self.app.refresh_current()

    def delete(self):
        iid = self._need()
        if not iid:
            return
        inv, _ = self.db.invoice(iid)
        if messagebox.askyesno("Delete invoice",
                               f"Delete invoice {inv['number']} for {inv['customer_name']} and all "
                               "payments recorded against it?\n\nThis cannot be undone.",
                               icon="warning", parent=self):
            self.db.delete_invoice(iid)
            try:
                X.saved_copy_path(inv).unlink(missing_ok=True)
            except OSError:
                pass
            self.refresh()

    def export(self, start=None, end=None):
        try:
            rows = self._rows(start, end) if start else self._rows()
        except ValueError as e:
            messagebox.showerror("Check the dates", str(e), parent=self)
            return
        headers = ["Invoice No", "Date", "Customer", "Customer GSTIN", "Place of supply",
                   "Taxable", "CGST", "SGST", "IGST", "Round off", "Total", "Received", "Balance",
                   "Status"]
        data = [[r["number"], B.show_date(r["date"]), r["customer_name"], r["customer_gstin"],
                 r["place_of_supply"], r["taxable"], r["cgst"], r["sgst"], r["igst"], r["round_off"],
                 r["total"], B.r2(r["received"]), r["balance"], r["status"]] for r in rows]
        export_csv(self, f"sales_register_{date.today():%Y%m%d}.csv", headers, data)

    def _filtered(self, start=None, end=None):
        try:
            return self._rows(start, end) if start else self._rows()
        except ValueError as e:
            messagebox.showerror("Check the dates", str(e), parent=self)
            return None

    def save_pdf(self):
        iid = self._need()
        if not iid:
            return
        inv, lines = self.db.invoice(iid)
        path = ask_save(self, "Save invoice as PDF", f"{X.safe_name(inv['number'])}.pdf", "pdf")
        if not path:
            return
        try:
            with busy(self):
                X.invoice_pdf(self.db.settings(), inv, lines, path)
        except (RuntimeError, OSError) as e:
            messagebox.showerror("PDF not saved", str(e), parent=self)
            return
        offer_open(self, path, "PDF")

    def save_excel(self):
        iid = self._need()
        if not iid:
            return
        inv, lines = self.db.invoice(iid)
        export_excel(self, f"{X.safe_name(inv['number'])}.xlsx",
                     [X.invoice_sheet(self.db.settings(), inv, lines)], "invoice")

    def export_excel(self, start=None, end=None):
        rows = self._filtered(start, end)
        if rows is None:
            return
        if not rows:
            messagebox.showinfo("Nothing to export", "No invoices match the dates and filter.",
                                parent=self)
            return
        lines = {r["id"]: self.db.invoice(r["id"])[1] for r in rows}
        export_excel(self, f"sales_register_{date.today():%Y%m%d}.xlsx",
                     X.register_sheets(rows, lines), "sales register")

    def export_pdfs(self):
        rows = self._filtered()
        if rows is None:
            return
        if not rows:
            messagebox.showinfo("Nothing to export", "No invoices match the dates and filter.",
                                parent=self)
            return
        if len(rows) > 10 and not messagebox.askyesno(
                "Save PDFs", f"Make PDFs of all {len(rows)} invoices in the list? This takes about "
                             f"a second per invoice.", parent=self):
            return
        folder = filedialog.askdirectory(parent=self, title="Choose a folder for the PDFs",
                                         initialdir=str(data_dir()))
        if not folder:
            return
        settings, done, failed = self.db.settings(), 0, []
        with busy(self):
            for i, r in enumerate(rows, 1):
                self.sel_lbl.config(text=f"Making PDF {i} of {len(rows)}: {r['number']}")
                self.update_idletasks()
                inv, lines = self.db.invoice(r["id"])
                try:
                    X.invoice_pdf(settings, inv, lines,
                                  Path(folder) / f"{X.safe_name(inv['number'])}.pdf")
                    done += 1
                except (RuntimeError, OSError) as e:
                    failed.append(f"{r['number']}: {e}")
                    if done == 0 and i == 1:
                        break
        self._on_select()
        if failed:
            messagebox.showerror("Some PDFs not saved", f"Saved {done}.\n\n" + "\n".join(failed[:8]),
                                 parent=self)
        if done and messagebox.askyesno("PDFs saved", f"Saved {done} PDFs to\n{folder}\n\n"
                                                      "Open the folder?", parent=self):
            os.startfile(folder)


class Dialog(tk.Toplevel):
    def __init__(self, app, title):
        super().__init__(app)
        self.app = app
        self.t = app.t
        self.title(title)
        self.configure(bg=self.t["bg"])
        self.transient(app)
        self.resizable(False, False)
        self.body = ttk.Frame(self, padding=20)
        self.body.pack(fill="both", expand=True)

    def run(self):
        self.update_idletasks()
        x = self.app.winfo_rootx() + (self.app.winfo_width() - self.winfo_width()) // 2
        y = self.app.winfo_rooty() + (self.app.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())
        self.wait_window()


class PaymentDialog(Dialog):
    def __init__(self, app, invoice_id):
        super().__init__(app, "Record payment")
        self.inv, _ = app.db.invoice(invoice_id)
        inv = self.inv
        ttk.Label(self.body, text=f"{inv['number']}  ·  {inv['customer_name']}",
                  font=(FONT, 12, "bold")).pack(anchor="w")
        ttk.Label(self.body, style="Muted.TLabel",
                  text=f"Total ₹ {B.fmt_money(inv['total'])}   Received ₹ "
                       f"{B.fmt_money(inv['received'])}   Balance ₹ {B.fmt_money(inv['balance'])}"
                  ).pack(anchor="w", pady=(2, 12))
        self.date_v = tk.StringVar(value=B.today_str())
        self.amt_v = tk.StringVar(value=plain(max(inv["balance"], 0)))
        self.mode_v = tk.StringVar(value="UPI")
        self.note_v = tk.StringVar()
        for label, maker in (
                ("Date (DD-MM-YYYY)", lambda p: ttk.Entry(p, textvariable=self.date_v)),
                ("Amount received", lambda p: ttk.Entry(p, textvariable=self.amt_v)),
                ("Mode", lambda p: ttk.Combobox(p, textvariable=self.mode_v, values=PAY_MODES)),
                ("Reference / note (UTR, cheque no.)", lambda p: ttk.Entry(p, textvariable=self.note_v))):
            b, w = labeled(self.body, label, maker, style=None)
            b.pack(fill="x", pady=4)
            if label.startswith("Amount"):
                w.focus_set()
                w.select_range(0, "end")
        btns = ttk.Frame(self.body)
        btns.pack(fill="x", pady=(14, 0))
        ttk.Button(btns, text="Save payment", style="Accent.TButton", command=self.ok).pack(side="right")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.bind("<Return>", lambda e: self.ok())
        self.run()

    def ok(self):
        try:
            when = B.parse_date(self.date_v.get())
            amount = B.to_number(self.amt_v.get(), "Amount")
            if amount <= 0:
                raise ValueError("Amount must be more than zero.")
        except ValueError as e:
            messagebox.showerror("Check the payment", str(e), parent=self)
            return
        if amount > self.inv["balance"] + 0.005 and not messagebox.askyesno(
                "More than the balance",
                f"₹ {B.fmt_money(amount)} is more than the balance of "
                f"₹ {B.fmt_money(self.inv['balance'])}. Record it anyway?", parent=self):
            return
        self.app.db.add_payment(self.inv["id"], when, amount, self.mode_v.get(), self.note_v.get().strip())
        self.destroy()


class PaymentHistory(Dialog):
    def __init__(self, app, invoice_id):
        super().__init__(app, "Payments received")
        self.invoice_id = invoice_id
        inv, _ = app.db.invoice(invoice_id)
        ttk.Label(self.body, text=f"{inv['number']}  ·  {inv['customer_name']}",
                  font=(FONT, 12, "bold")).pack(anchor="w", pady=(0, 10))
        holder = card(self.body, self.t)
        holder.pack(fill="both", expand=True)
        tf, self.tree = make_tree(holder, self.t, [
            ("date", "Date", 95, "w"), ("amount", "Amount", 110, "e"), ("mode", "Mode", 110, "w"),
            ("note", "Note", 200, "w")], height=8)
        tf.pack(fill="both", expand=True)
        self.sum_lbl = ttk.Label(self.body, style="Muted.TLabel")
        self.sum_lbl.pack(anchor="w", pady=(8, 0))
        btns = ttk.Frame(self.body)
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Add payment", command=self.add).pack(side="right", padx=8)
        ttk.Button(btns, text="Delete selected", command=self.delete).pack(side="left")
        self.load()
        self.run()

    def load(self):
        inv, _ = self.app.db.invoice(self.invoice_id)
        self.tree.delete(*self.tree.get_children())
        for p in self.app.db.payments(self.invoice_id):
            self.tree.insert("", "end", iid=str(p["id"]), values=(
                B.show_date(p["date"]), B.fmt_money(p["amount"]), p["mode"], p["note"]))
        self.sum_lbl.config(text=f"Total ₹ {B.fmt_money(inv['total'])}    Received "
                                 f"₹ {B.fmt_money(inv['received'])}    Balance "
                                 f"₹ {B.fmt_money(inv['balance'])}    ({inv['status']})")

    def add(self):
        self.grab_release()
        PaymentDialog(self.app, self.invoice_id)
        self.grab_set()
        self.load()

    def delete(self):
        pid = selected_id(self.tree)
        if pid and messagebox.askyesno("Delete payment", "Delete the selected payment?", parent=self):
            self.app.db.delete_payment(pid)
            self.load()


# ===================================================== customers and items

class MasterPage(Page):
    """List on the left, edit form on the right."""
    title = subtitle = ""
    fields = []      # (key, label, kind, values)
    columns = []     # (key, heading, width, anchor)

    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        bar = self.header(self.title, self.subtitle)
        self.search_v = tk.StringVar()
        sb, se = labeled(bar, "Search", lambda p: ttk.Entry(p, textvariable=self.search_v, width=30),
                         style=None)
        sb.pack(side="right")
        self.search_v.trace_add("write", lambda *a: self.refresh())
        self.sel_id = None

        form = card(self, t, width=340)
        form.pack(side="right", fill="y", padx=(18, 0))
        form.pack_propagate(False)
        self.form_title = ttk.Label(form, text="", style="H2.TLabel")
        self.form_title.pack(anchor="w", padx=18, pady=(16, 6))
        self.v = {}
        for key, label, kind, values in self.fields:
            self.v[key] = tk.StringVar()
            if kind == "combo":
                maker = lambda p, k=key, vals=values: ttk.Combobox(p, textvariable=self.v[k], values=vals)
            else:
                maker = lambda p, k=key: ttk.Entry(p, textvariable=self.v[k])
            b, _ = labeled(form, label, maker)
            b.pack(fill="x", padx=18, pady=4)
        btns = ttk.Frame(form, style="Card.TFrame")
        btns.pack(fill="x", padx=18, pady=(14, 0))
        for col, (text, cmd, style) in enumerate((("Save", self.save, "Accent.TButton"),
                                                  ("New", self.new, "TButton"),
                                                  ("Delete", self.delete, "TButton"))):
            btns.columnconfigure(col, weight=1, uniform="b")  # three equal buttons that always fit
            ttk.Button(btns, text=text, style=style, command=cmd, width=1).grid(
                row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0))
        self.extra_buttons(form)

        table = card(self, t)
        table.pack(side="left", fill="both", expand=True)
        tf, self.tree = make_tree(table, t, self.columns)
        tf.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        self.new()

    def extra_buttons(self, form):
        pass

    def new(self):
        self.sel_id = None
        for v in self.v.values():
            v.set("")
        self.set_defaults()
        self.form_title.config(text=f"Add {self.noun}")
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

    def set_defaults(self):
        pass

    def on_select(self):
        iid = selected_id(self.tree)
        if not iid:
            return
        row = self.find(iid)
        if not row:
            return
        self.sel_id = iid
        for key, *_ in self.fields:
            val = row.get(key)
            self.v[key].set(plain(val) if isinstance(val, float) else (val or ""))
        self.form_title.config(text=f"Edit {self.noun}")

    def save(self):
        data = {k: v.get() for k, v in self.v.items()}
        try:
            self.store(data, self.sel_id)
        except ValueError as e:
            messagebox.showerror("Check the details", str(e), parent=self)
            return
        except sqlite3.IntegrityError:
            messagebox.showerror("Already exists", f"A {self.noun} with that name already exists.",
                                 parent=self)
            return
        self.new()
        self.refresh()

    def delete(self):
        if not self.sel_id:
            messagebox.showinfo("Pick one", f"Select a {self.noun} in the list first.", parent=self)
            return
        if messagebox.askyesno("Delete", f"Delete this {self.noun}? Saved invoices keep their copy "
                                         "of the details.", parent=self):
            self.remove(self.sel_id)
            self.new()
            self.refresh()


class CustomersPage(MasterPage):
    title, subtitle, noun = "Customers", "Parties you bill, and what each one owes", "customer"
    fields = [("name", "Name", "entry", None), ("phone", "Phone", "entry", None),
              ("email", "Email", "entry", None), ("gstin", "GSTIN", "entry", None),
              ("state", "State", "combo", STATES), ("address", "Address", "entry", None)]
    columns = [("name", "Name", 200, "w"), ("phone", "Phone", 110, "w"), ("gstin", "GSTIN", 150, "w"),
               ("state", "State", 120, "w"), ("balance", "Balance due", 110, "e")]

    def extra_buttons(self, form):
        ttk.Button(form, text="Show this customer's invoices", command=self.show_invoices).pack(
            fill="x", padx=18, pady=(18, 0))

    def show_invoices(self):
        if not self.sel_id:
            return
        name = self.v["name"].get()
        page = self.app.pages["invoices"]
        page.status_v.set("All")
        self.app.show("invoices")
        page.search_v.set(name)

    def find(self, iid):
        return next((c for c in self._rows if c["id"] == iid), None)

    def store(self, data, iid):
        self.db.save_customer(data, iid)

    def remove(self, iid):
        self.db.delete_customer(iid)

    def refresh(self):
        self._rows = self.db.customers(self.search_v.get())
        self.tree.delete(*self.tree.get_children())
        for c in self._rows:
            tag = ("Unpaid",) if c["balance"] > 0.005 else ()
            self.tree.insert("", "end", iid=str(c["id"]), tags=tag, values=(
                c["name"], c["phone"], c["gstin"], c["state"], B.fmt_money(c["balance"])))


class ItemsPage(MasterPage):
    title, subtitle, noun = "Items & services", "Saved once, picked on every bill", "item"
    fields = [("name", "Name", "entry", None), ("hsn", "HSN / SAC code", "entry", None),
              ("unit", "Unit", "combo", UNITS), ("rate", "Rate (before GST)", "entry", None),
              ("gst_rate", "GST %", "combo", GST_RATES)]
    columns = [("name", "Name", 240, "w"), ("hsn", "HSN/SAC", 100, "w"), ("unit", "Unit", 70, "w"),
               ("rate", "Rate", 110, "e"), ("gst", "GST %", 70, "e")]

    def set_defaults(self):
        self.v["unit"].set("Nos")
        self.v["gst_rate"].set("18")

    def find(self, iid):
        return next((i for i in self._rows if i["id"] == iid), None)

    def store(self, data, iid):
        self.db.save_item(data, iid)

    def remove(self, iid):
        self.db.delete_item(iid)

    def refresh(self):
        self._rows = self.db.items(self.search_v.get())
        self.tree.delete(*self.tree.get_children())
        for i in self._rows:
            self.tree.insert("", "end", iid=str(i["id"]), values=(
                i["name"], i["hsn"], i["unit"], B.fmt_money(i["rate"]), f"{B.fmt_num(i['gst_rate'])}%"))


# =============================================================== expenses

class ExpensesPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        self.header("Expense book", "Money going out of the business")
        self.sel_id = None
        self.v = {k: tk.StringVar() for k in ("date", "category", "description", "amount", "mode")}

        form = card(self, t)
        form.pack(fill="x")
        row = ttk.Frame(form, style="Card.TFrame")
        row.pack(fill="x", padx=16, pady=12)
        specs = [("date", "Date (DD-MM-YYYY)", 2, "entry", None),
                 ("category", "Category", 2, "combo", EXPENSE_CATEGORIES),
                 ("description", "Description", 4, "entry", None),
                 ("amount", "Amount", 2, "entry", None), ("mode", "Paid by", 2, "combo", PAY_MODES)]
        for col, (key, label, weight, kind, vals) in enumerate(specs):
            row.columnconfigure(col, weight=weight, uniform="exp")
            if kind == "combo":
                maker = lambda p, k=key, vv=vals: ttk.Combobox(p, textvariable=self.v[k], values=vv)
            else:
                maker = lambda p, k=key: ttk.Entry(p, textvariable=self.v[k])
            b, w = labeled(row, label, maker)
            b.grid(row=0, column=col, sticky="ew", padx=4)
            w.bind("<Return>", lambda e: self.save())
            if key == "category":
                self.cat_combo = w
        bx = ttk.Frame(row, style="Card.TFrame")
        bx.grid(row=0, column=len(specs), sticky="se", padx=(8, 0))
        self.save_btn = ttk.Button(bx, text="Add", style="Accent.TButton", command=self.save)
        self.save_btn.pack(side="left")
        ttk.Button(bx, text="New", command=self.new).pack(side="left", padx=6)
        ttk.Button(bx, text="Delete", command=self.delete).pack(side="left")

        fy_start, fy_end = B.financial_year()
        self.from_v = tk.StringVar(value=fy_start.strftime("%d-%m-%Y"))
        self.to_v = tk.StringVar(value=fy_end.strftime("%d-%m-%Y"))
        self.search_v = tk.StringVar()
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=12)
        for label, var, width in (("From", self.from_v, 12), ("To", self.to_v, 12),
                                  ("Search category or description", self.search_v, 30)):
            b, w = labeled(bar, label, lambda p, v=var, wd=width: ttk.Entry(p, textvariable=v, width=wd),
                           style=None)
            b.pack(side="left", padx=(0, 10))
            w.bind("<Return>", lambda e: self.refresh())
        self.search_v.trace_add("write", lambda *a: self.refresh())
        ttk.Button(bar, text="CSV", command=self.export).pack(side="right", anchor="s")
        ttk.Button(bar, text="Export Excel", style="Accent.TButton", command=self.export_excel).pack(
            side="right", anchor="s", padx=(8, 4))
        ttk.Button(bar, text="Show", command=self.refresh).pack(side="right", anchor="s", padx=8)

        table = card(self, t)
        table.pack(fill="both", expand=True)
        tf, self.tree = make_tree(table, t, [
            ("date", "Date", 95, "w"), ("category", "Category", 150, "w"),
            ("description", "Description", 320, "w"), ("mode", "Paid by", 110, "w"),
            ("amount", "Amount", 120, "e")])
        tf.pack(fill="both", expand=True)
        self.foot = tk.Label(table, text="", bg=t["heading"], fg=t["text"], anchor="w",
                             font=(FONT, 10), padx=14, pady=8)
        self.foot.pack(fill="x", side="bottom")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        self.new()

    def new(self):
        self.sel_id = None
        for v in self.v.values():
            v.set("")
        self.v["date"].set(B.today_str())
        self.v["mode"].set("Cash")
        self.save_btn.config(text="Add")
        if self.tree.selection():
            self.tree.selection_remove(self.tree.selection())

    def on_select(self):
        iid = selected_id(self.tree)
        row = next((r for r in getattr(self, "_rows", []) if r["id"] == iid), None)
        if not row:
            return
        self.sel_id = iid
        self.v["date"].set(B.show_date(row["date"]))
        self.v["category"].set(row["category"])
        self.v["description"].set(row["description"])
        self.v["amount"].set(plain(row["amount"]))
        self.v["mode"].set(row["mode"])
        self.save_btn.config(text="Update")

    def save(self):
        data = {k: v.get() for k, v in self.v.items()}
        try:
            data["date"] = B.parse_date(data["date"])
            self.db.save_expense(data, self.sel_id)
        except ValueError as e:
            messagebox.showerror("Check the expense", str(e), parent=self)
            return
        self.new()
        self.refresh()

    def delete(self):
        if self.sel_id and messagebox.askyesno("Delete", "Delete the selected expense?", parent=self):
            self.db.delete_expense(self.sel_id)
            self.new()
            self.refresh()

    def _get_rows(self):
        start, end = date_range(self.from_v, self.to_v)
        return self.db.expenses(start, end, self.search_v.get())

    def refresh(self):
        cats = list(dict.fromkeys(EXPENSE_CATEGORIES + self.db.expense_categories()))
        self.cat_combo["values"] = cats
        try:
            self._rows = self._get_rows()
        except ValueError as e:
            self.foot.config(text=str(e))
            return
        self.tree.delete(*self.tree.get_children())
        for r in self._rows:
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                B.show_date(r["date"]), r["category"], r["description"], r["mode"],
                B.fmt_money(r["amount"])))
        total = sum(r["amount"] for r in self._rows)
        self.foot.config(text=f"{len(self._rows)} entries      Total ₹ {B.fmt_money(total)}")

    def export(self):
        try:
            rows = self._get_rows()
        except ValueError as e:
            messagebox.showerror("Check the dates", str(e), parent=self)
            return
        export_csv(self, f"expenses_{date.today():%Y%m%d}.csv",
                   ["Date", "Category", "Description", "Paid by", "Amount"],
                   [[B.show_date(r["date"]), r["category"], r["description"], r["mode"], r["amount"]]
                    for r in rows])

    def export_excel(self):
        try:
            rows = self._get_rows()
        except ValueError as e:
            messagebox.showerror("Check the dates", str(e), parent=self)
            return
        export_excel(self, f"expenses_{date.today():%Y%m%d}.xlsx", [X.expenses_sheet(rows)],
                     "expense book")


# =============================================================== settings

class SettingsPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app)
        t = self.t
        bar = self.header("Settings", "Your business details print on every invoice")
        ttk.Button(bar, text="Save settings", style="Accent.TButton", command=self.save).pack(side="right")

        cols = ttk.Frame(self)
        cols.pack(fill="both", expand=True)
        left = card(cols, t)
        left.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(cols, width=360)
        right.pack(side="right", fill="y", padx=(18, 0))
        right.pack_propagate(False)

        ttk.Label(left, text="Business", style="H2.TLabel").pack(anchor="w", padx=18, pady=(16, 4))
        grid = ttk.Frame(left, style="Card.TFrame")
        grid.pack(fill="x", padx=12)
        grid.columnconfigure(0, weight=1, uniform="s")
        grid.columnconfigure(1, weight=1, uniform="s")
        self.v = {}
        simple = [("business_name", "Business name", "entry", 0, 0),
                  ("gstin", "GSTIN (leave empty if not registered)", "entry", 0, 1),
                  ("phone", "Phone", "entry", 1, 0), ("email", "Email", "entry", 1, 1),
                  ("state", "State (decides CGST+SGST or IGST)", "state", 2, 0),
                  ("invoice_prefix", "Invoice number prefix", "entry", 3, 0),
                  ("next_invoice_no", "Next invoice number", "entry", 3, 1)]
        for key, label, kind, r, c in simple:
            self.v[key] = tk.StringVar()
            if kind == "state":
                maker = lambda p, k=key: ttk.Combobox(p, textvariable=self.v[k], values=STATES)
            else:
                maker = lambda p, k=key: ttk.Entry(p, textvariable=self.v[k])
            b, _ = labeled(grid, label, maker)
            b.grid(row=r, column=c, sticky="ew", padx=6, pady=5)
        self.texts = {}
        for key, label, h in (("address", "Address", 3), ("bank_details", "Bank details (printed on the bill)", 3),
                              ("terms", "Terms / footer note", 3)):
            ttk.Label(left, text=label, style="CardMuted.TLabel").pack(anchor="w", padx=18, pady=(8, 2))
            txt = tk.Text(left, height=h, **text_widget_colors(t))
            txt.pack(fill="x", padx=18)
            self.texts[key] = txt

        # theme picker
        th = card(right, t)
        th.pack(fill="x")
        ttk.Label(th, text="Theme", style="H2.TLabel").pack(anchor="w", padx=18, pady=(16, 8))
        self.theme_v = tk.StringVar(value=app.theme_key)
        for key, theme in THEMES.items():
            row = tk.Frame(th, bg=t["surface"])
            row.pack(fill="x", padx=18, pady=4)
            sw = tk.Canvas(row, width=72, height=22, bg=t["surface"], highlightthickness=0)
            for i, k in enumerate(("bg", "accent", "due", "rail")):
                sw.create_rectangle(i * 18, 2, i * 18 + 18, 20, fill=theme[k], outline=t["border"])
            sw.pack(side="left")
            ttk.Radiobutton(row, text=theme["name"], value=key, variable=self.theme_v,
                            style="Card.TRadiobutton",
                            command=lambda: app.set_theme(self.theme_v.get())).pack(side="left", padx=10)
        tk.Frame(th, bg=t["surface"], height=12).pack()

        data = card(right, t)
        data.pack(fill="x", pady=(16, 0))
        ttk.Label(data, text="Your data", style="H2.TLabel").pack(anchor="w", padx=18, pady=(16, 4))
        ttk.Label(data, text=str(self.db.path), style="CardMuted.TLabel", wraplength=310).pack(
            anchor="w", padx=18)
        ttk.Button(data, text="Back up now", command=app.backup).pack(fill="x", padx=18, pady=(12, 0))
        ttk.Button(data, text="Invoice PDFs folder", command=app.open_saved_invoices).pack(
            fill="x", padx=18, pady=(8, 0))
        ttk.Button(data, text="Open data folder", command=lambda: os.startfile(data_dir())).pack(
            fill="x", padx=18, pady=(8, 16))
        ttk.Label(right, text=f"BillBook {__version__}", style="Muted.TLabel").pack(anchor="w", pady=12)

    def refresh(self):
        s = self.db.settings()
        for k, v in self.v.items():
            v.set(s.get(k, ""))
        for k, txt in self.texts.items():
            txt.delete("1.0", "end")
            txt.insert("1.0", s.get(k, ""))

    def save(self):
        values = {k: v.get().strip() for k, v in self.v.items()}
        values.update({k: txt.get("1.0", "end").strip() for k, txt in self.texts.items()})
        values["gstin"] = values["gstin"].upper()
        if not values["business_name"]:
            messagebox.showerror("Check settings", "Business name is required.", parent=self)
            return
        if not values["next_invoice_no"].isdigit() or int(values["next_invoice_no"]) < 1:
            messagebox.showerror("Check settings", "Next invoice number must be a whole number.", parent=self)
            return
        self.db.save_settings(values)
        editor = self.app.pages["new"]
        if editor.editing_id is None and not editor.lines:
            editor.v["number"].set(self.db.suggest_invoice_number())
        messagebox.showinfo("Saved", "Settings saved.", parent=self)


# ==================================================================== app

PAGES = {"dashboard": DashboardPage, "new": InvoiceEditorPage, "invoices": InvoicesPage,
         "customers": CustomersPage, "items": ItemsPage, "expenses": ExpensesPage,
         "settings": SettingsPage}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.db = DB(data_dir() / "billbook.db")
        self.title("BillBook – Billing & Records")
        self._set_icon()
        self.geometry("1320x820")
        self.minsize(1120, 680)
        try:
            self.state("zoomed")
        except tk.TclError:
            pass
        self.current = "dashboard"
        self.build()
        for keys, page in (("d", "dashboard"), ("n", "new"), ("i", "invoices"), ("e", "expenses")):
            self.bind_all(f"<Control-{keys}>", lambda e, p=page: self.show(p))
            self.bind_all(f"<Control-{keys.upper()}>", lambda e, p=page: self.show(p))
        for k in ("s", "S"):
            self.bind_all(f"<Control-{k}>", lambda e: self._editor_save(False))
        for k in ("p", "P"):
            self.bind_all(f"<Control-{k}>", lambda e: self._editor_save(True))
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    @property
    def theme_key(self):
        key = self.db.settings().get("theme", "teal")
        return key if key in THEMES else "teal"

    def build(self):
        for w in self.winfo_children():
            w.destroy()
        self.t = t = get_theme(self.theme_key)
        apply_style(self, t)

        rail = tk.Frame(self, bg=t["rail"], width=210)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        tk.Label(rail, text="BillBook", bg=t["rail"], fg=t["rail_title"],
                 font=(FONT, 19, "bold")).pack(anchor="w", padx=22, pady=(24, 20))
        self.nav = {}
        for key, label, shortcut in NAV:
            row = tk.Frame(rail, bg=t["rail"])
            row.pack(fill="x", padx=10, pady=1)
            mark = tk.Frame(row, bg=t["rail"], width=4)
            mark.pack(side="left", fill="y")
            btn = tk.Button(row, text=f"  {label}", anchor="w", relief="flat", bd=0, cursor="hand2",
                            font=(FONT, 11), padx=10, pady=9, bg=t["rail"], fg=t["rail_fg"],
                            activebackground=t["rail_active"], activeforeground=t["rail_active_fg"],
                            command=lambda k=key: self.show(k))
            btn.pack(side="left", fill="x", expand=True)
            if shortcut:
                hint = tk.Label(row, text=shortcut, bg=t["rail"], fg=t["rail_muted"], font=(MONO, 8))
                hint.pack(side="right", padx=(0, 8))
                hint.bind("<Button-1>", lambda e, k=key: self.show(k))
            else:
                hint = None
            self.nav[key] = (row, mark, btn, hint)

        foot = tk.Frame(rail, bg=t["rail"])
        foot.pack(side="bottom", fill="x", padx=22, pady=18)
        tk.Label(foot, text="Theme", bg=t["rail"], fg=t["rail_muted"], font=(FONT, 9)).pack(anchor="w")
        dots = tk.Frame(foot, bg=t["rail"])
        dots.pack(anchor="w", pady=(6, 0))
        for key, theme in THEMES.items():
            c = tk.Canvas(dots, width=26, height=26, bg=t["rail"], highlightthickness=0, cursor="hand2")
            if key == self.theme_key:
                c.create_oval(1, 1, 25, 25, outline=t["rail_title"], width=2)
            c.create_oval(5, 5, 21, 21, fill=theme["accent"], outline="")
            c.bind("<Button-1>", lambda e, k=key: self.set_theme(k))
            c.pack(side="left", padx=(0, 6))
            _Tip(c, theme["name"])

        content = ttk.Frame(self)
        content.pack(side="left", fill="both", expand=True)
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        self.pages = {}
        for key, cls in PAGES.items():
            page = cls(content, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        self.show(self.current)

    def show(self, key):
        self.current = key
        t = self.t
        for k, (row, mark, btn, hint) in self.nav.items():
            active = k == key
            bg = t["rail_active"] if active else t["rail"]
            row.config(bg=bg)
            mark.config(bg=t["rail_dot"] if active else bg)
            btn.config(bg=bg, fg=t["rail_active_fg"] if active else t["rail_fg"],
                       font=(FONT, 11, "bold" if active else "normal"))
            if hint:
                hint.config(bg=bg)
        page = self.pages[key]
        page.tkraise()
        page.refresh()

    def refresh_current(self):
        self.pages[self.current].refresh()

    def set_theme(self, key):
        if key == self.theme_key:
            return
        editor = self.pages.get("new")
        if editor and editor.is_dirty() and not messagebox.askyesno(
                "Change theme", "Changing the theme clears the bill you are writing. Continue?"):
            self.pages["settings"].theme_v.set(self.theme_key)
            return
        self.db.save_settings({"theme": key})
        self.build()

    def _editor_save(self, print_after):
        if self.current == "new":
            self.pages["new"].save(print_after=print_after)

    def _set_icon(self):
        assets = Path(__file__).resolve().parent / "assets"
        try:
            self.iconbitmap(default=str(assets / "billbook.ico"))  # this window and every dialog
        except tk.TclError:
            pass
        try:
            self._icons = [tk.PhotoImage(file=str(assets / n)) for n in ("billbook.png",
                                                                       "billbook_32.png")]
            self.iconphoto(True, *self._icons)
        except tk.TclError:
            pass

    def keep_pdf_copy(self, invoice_id):
        """Save a PDF copy of the invoice under Documents\\BillBook\\Invoices, in the background."""
        inv, lines = self.db.invoice(invoice_id)
        if not inv:
            return
        html_text = X.render_invoice(self.db.settings(), inv, lines)
        path = X.saved_copy_path(inv)

        def work():
            try:
                X.html_to_pdf(html_text, path)
            except (RuntimeError, OSError):
                pass  # the invoice itself is safe in the database; the PDF copy is a convenience
        threading.Thread(target=work, daemon=True).start()

    def open_saved_invoices(self):
        folder = data_dir() / "Invoices"
        folder.mkdir(exist_ok=True)
        os.startfile(folder)

    def print_invoice(self, invoice_id):
        inv, lines = self.db.invoice(invoice_id)
        if inv:
            open_invoice(self.db.settings(), inv, lines)

    def backup(self):
        name = f"billbook_backup_{datetime.now():%Y%m%d_%H%M}.db"
        path = filedialog.asksaveasfilename(parent=self, title="Save a backup", initialfile=name,
                                            defaultextension=".db",
                                            filetypes=[("BillBook backup", "*.db")])
        if not path:
            return
        try:
            self.db.backup(path)
        except (OSError, sqlite3.Error) as e:
            messagebox.showerror("Backup failed", str(e), parent=self)
            return
        messagebox.showinfo("Backup saved", f"Your data was copied to\n{path}", parent=self)

    def on_close(self):
        editor = self.pages.get("new")
        if editor and editor.is_dirty() and not messagebox.askyesno(
                "Quit BillBook", "The bill you are writing is not saved. Quit anyway?"):
            return
        self.db.close()
        self.destroy()


class _Tip:
    """Tiny hover tooltip."""

    def __init__(self, widget, text):
        self.widget, self.text, self.win = widget, text, None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def show(self, _):
        x = self.widget.winfo_rootx() + 30
        y = self.widget.winfo_rooty() + 2
        self.win = tk.Toplevel(self.widget)
        self.win.wm_overrideredirect(True)
        self.win.geometry(f"+{x}+{y}")
        tk.Label(self.win, text=self.text, bg="#222222", fg="#FFFFFF", padx=6, pady=2,
                 font=(FONT, 9)).pack()

    def hide(self, _):
        if self.win:
            self.win.destroy()
            self.win = None


def main():
    try:  # crisp text on high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:  # own taskbar button and icon instead of Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BillBook.Desktop")
    except Exception:
        pass
    App().mainloop()

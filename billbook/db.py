"""SQLite storage. One file holds everything, so a backup is a single copy."""

import os
import sqlite3
from pathlib import Path

from . import billing as B

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS customers (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone    TEXT DEFAULT '',
    email    TEXT DEFAULT '',
    address  TEXT DEFAULT '',
    gstin    TEXT DEFAULT '',
    state    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS items (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    hsn       TEXT DEFAULT '',
    unit      TEXT DEFAULT 'Nos',
    rate      REAL NOT NULL DEFAULT 0,
    gst_rate  REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS invoices (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    number           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    date             TEXT NOT NULL,
    customer_id      INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    customer_name    TEXT NOT NULL,
    customer_address TEXT DEFAULT '',
    customer_gstin   TEXT DEFAULT '',
    customer_phone   TEXT DEFAULT '',
    place_of_supply  TEXT DEFAULT '',
    interstate       INTEGER NOT NULL DEFAULT 0,
    taxable          REAL NOT NULL DEFAULT 0,
    cgst             REAL NOT NULL DEFAULT 0,
    sgst             REAL NOT NULL DEFAULT 0,
    igst             REAL NOT NULL DEFAULT 0,
    round_off        REAL NOT NULL DEFAULT 0,
    total            REAL NOT NULL DEFAULT 0,
    notes            TEXT DEFAULT '',
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS invoice_lines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id   INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,
    description  TEXT NOT NULL,
    hsn          TEXT DEFAULT '',
    qty          REAL NOT NULL,
    unit         TEXT DEFAULT '',
    rate         REAL NOT NULL,
    discount_pct REAL NOT NULL DEFAULT 0,
    gst_rate     REAL NOT NULL DEFAULT 0,
    taxable      REAL NOT NULL,
    tax          REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    amount     REAL NOT NULL,
    mode       TEXT DEFAULT 'Cash',
    note       TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,
    category    TEXT DEFAULT '',
    description TEXT DEFAULT '',
    amount      REAL NOT NULL,
    mode        TEXT DEFAULT 'Cash'
);

CREATE INDEX IF NOT EXISTS ix_invoices_date ON invoices(date);
CREATE INDEX IF NOT EXISTS ix_payments_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS ix_expenses_date ON expenses(date);
"""

DEFAULT_SETTINGS = {
    "business_name": "My Business",
    "address": "",
    "phone": "",
    "email": "",
    "gstin": "",
    "state": "",
    "invoice_prefix": "INV-",
    "next_invoice_no": "1",
    "bank_details": "",
    "terms": "Thank you for your business.",
}


def data_dir():
    """Documents\\BillBook (override with the BILLBOOK_DATA environment variable)."""
    override = os.environ.get("BILLBOOK_DATA")
    base = Path(override) if override else Path.home() / "Documents" / "BillBook"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _status(total, received):
    balance = B.r2(total - received)
    if balance <= 0.005:
        return balance, "Paid"
    return balance, ("Partial" if received > 0 else "Unpaid")


class DB:
    def __init__(self, path):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        with self.conn:
            for k, v in DEFAULT_SETTINGS.items():
                self.conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))

    # ------------------------------------------------------------ helpers
    def _all(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def _one(self, sql, args=()):
        r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None

    def _run(self, sql, args=()):
        with self.conn:
            return self.conn.execute(sql, args).lastrowid

    def close(self):
        self.conn.close()

    def backup(self, dest):
        target = sqlite3.connect(dest)
        with target:
            self.conn.backup(target)
        target.close()

    # ----------------------------------------------------------- settings
    def settings(self):
        return {r["key"]: r["value"] for r in self._all("SELECT key, value FROM settings")}

    def save_settings(self, values):
        with self.conn:
            for k, v in values.items():
                self.conn.execute(
                    "INSERT INTO settings(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, str(v)))

    # ---------------------------------------------------------- customers
    def customers(self, search=""):
        like = f"%{search.strip()}%"
        return self._all(
            """SELECT c.*,
                      COALESCE((SELECT SUM(total) FROM invoices i WHERE i.customer_id = c.id), 0)
                    - COALESCE((SELECT SUM(p.amount) FROM payments p JOIN invoices i ON i.id = p.invoice_id
                                WHERE i.customer_id = c.id), 0) AS balance
               FROM customers c
               WHERE c.name LIKE ? OR c.phone LIKE ? OR c.gstin LIKE ?
               ORDER BY c.name COLLATE NOCASE""", (like, like, like))

    def customer_by_name(self, name):
        return self._one("SELECT * FROM customers WHERE name = ? COLLATE NOCASE", (name.strip(),))

    def save_customer(self, data, cid=None):
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Customer name is required.")
        vals = (name, data.get("phone", "").strip(), data.get("email", "").strip(),
                data.get("address", "").strip(), data.get("gstin", "").strip().upper(),
                data.get("state", "").strip())
        if cid:
            self._run("UPDATE customers SET name=?, phone=?, email=?, address=?, gstin=?, state=? "
                      "WHERE id=?", vals + (cid,))
            return cid
        return self._run("INSERT INTO customers(name, phone, email, address, gstin, state) "
                         "VALUES (?, ?, ?, ?, ?, ?)", vals)

    def delete_customer(self, cid):
        self._run("DELETE FROM customers WHERE id = ?", (cid,))

    # -------------------------------------------------------------- items
    def items(self, search=""):
        like = f"%{search.strip()}%"
        return self._all("SELECT * FROM items WHERE name LIKE ? OR hsn LIKE ? "
                         "ORDER BY name COLLATE NOCASE", (like, like))

    def item_by_name(self, name):
        return self._one("SELECT * FROM items WHERE name = ? COLLATE NOCASE", (name.strip(),))

    def save_item(self, data, iid=None):
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("Item name is required.")
        rate = B.to_number(data.get("rate", 0), "Rate")
        gst = B.to_number(data.get("gst_rate", 0), "GST %", maximum=100)
        vals = (name, data.get("hsn", "").strip(), data.get("unit", "").strip() or "Nos", rate, gst)
        if iid:
            self._run("UPDATE items SET name=?, hsn=?, unit=?, rate=?, gst_rate=? WHERE id=?",
                      vals + (iid,))
            return iid
        return self._run("INSERT INTO items(name, hsn, unit, rate, gst_rate) VALUES (?, ?, ?, ?, ?)",
                         vals)

    def delete_item(self, iid):
        self._run("DELETE FROM items WHERE id = ?", (iid,))

    # ----------------------------------------------------------- invoices
    def _invoice_number(self, n):
        return f"{self.settings().get('invoice_prefix', '')}{n:04d}"

    def suggest_invoice_number(self):
        try:
            n = max(1, int(self.settings().get("next_invoice_no", "1")))
        except ValueError:
            n = 1
        while self._one("SELECT 1 FROM invoices WHERE number = ?", (self._invoice_number(n),)):
            n += 1
        return self._invoice_number(n)

    def save_invoice(self, header, lines, invoice_id=None):
        """Insert or update an invoice with its lines. Totals are always recomputed here."""
        calc = B.compute_lines(lines, header.get("interstate"))
        fields = ("number", "date", "customer_id", "customer_name", "customer_address",
                  "customer_gstin", "customer_phone", "place_of_supply", "interstate", "notes")
        vals = [header.get(f, "") for f in fields]
        vals[fields.index("interstate")] = 1 if header.get("interstate") else 0
        vals[fields.index("customer_id")] = header.get("customer_id")
        totals = [calc[k] for k in ("taxable", "cgst", "sgst", "igst", "round_off", "total")]

        with self.conn:
            if invoice_id:
                self.conn.execute(
                    "UPDATE invoices SET number=?, date=?, customer_id=?, customer_name=?, "
                    "customer_address=?, customer_gstin=?, customer_phone=?, place_of_supply=?, "
                    "interstate=?, notes=?, taxable=?, cgst=?, sgst=?, igst=?, round_off=?, total=? "
                    "WHERE id=?", vals + totals + [invoice_id])
                self.conn.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (invoice_id,))
            else:
                invoice_id = self.conn.execute(
                    "INSERT INTO invoices(number, date, customer_id, customer_name, customer_address, "
                    "customer_gstin, customer_phone, place_of_supply, interstate, notes, "
                    "taxable, cgst, sgst, igst, round_off, total) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    vals + totals).lastrowid
                self._bump_invoice_counter(header["number"])
            for pos, ln in enumerate(calc["lines"], 1):
                self.conn.execute(
                    "INSERT INTO invoice_lines(invoice_id, position, description, hsn, qty, unit, "
                    "rate, discount_pct, gst_rate, taxable, tax) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (invoice_id, pos, ln["description"], ln.get("hsn", ""), ln["qty"],
                     ln.get("unit", ""), ln["rate"], ln["discount_pct"], ln["gst_rate"],
                     ln["taxable"], ln["tax"]))
        return invoice_id

    def _bump_invoice_counter(self, number):
        s = {r["key"]: r["value"] for r in
             self.conn.execute("SELECT key, value FROM settings").fetchall()}
        prefix = s.get("invoice_prefix", "")
        suffix = number[len(prefix):] if number.startswith(prefix) else ""
        if suffix.isdigit():
            try:
                current = int(s.get("next_invoice_no", "1"))
            except ValueError:
                current = 1
            if int(suffix) >= current:
                self.conn.execute("UPDATE settings SET value = ? WHERE key = 'next_invoice_no'",
                                  (str(int(suffix) + 1),))

    def invoice(self, invoice_id):
        inv = self._one("SELECT * FROM invoices WHERE id = ?", (invoice_id,))
        lines = self._all("SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY position",
                          (invoice_id,))
        if inv:
            inv["received"] = self._one(
                "SELECT COALESCE(SUM(amount), 0) AS s FROM payments WHERE invoice_id = ?",
                (invoice_id,))["s"]
            inv["balance"], inv["status"] = _status(inv["total"], inv["received"])
        return inv, lines

    def invoices(self, date_from="0000-01-01", date_to="9999-12-31", search="", status="All"):
        like = f"%{search.strip()}%"
        rows = self._all(
            """SELECT i.*, COALESCE((SELECT SUM(amount) FROM payments p WHERE p.invoice_id = i.id), 0)
                      AS received
               FROM invoices i
               WHERE i.date BETWEEN ? AND ?
                 AND (i.number LIKE ? OR i.customer_name LIKE ? OR i.customer_gstin LIKE ?)
               ORDER BY i.date DESC, i.id DESC""", (date_from, date_to, like, like, like))
        out = []
        for r in rows:
            r["balance"], r["status"] = _status(r["total"], r["received"])
            if status in ("All", "", None) or r["status"] == status or \
                    (status == "Outstanding" and r["status"] != "Paid"):
                out.append(r)
        return out

    def delete_invoice(self, invoice_id):
        self._run("DELETE FROM invoices WHERE id = ?", (invoice_id,))

    # ----------------------------------------------------------- payments
    def add_payment(self, invoice_id, date_iso, amount, mode="Cash", note=""):
        if amount <= 0:
            raise ValueError("Payment amount must be more than zero.")
        return self._run("INSERT INTO payments(invoice_id, date, amount, mode, note) "
                         "VALUES (?, ?, ?, ?, ?)", (invoice_id, date_iso, B.r2(amount), mode, note))

    def payments(self, invoice_id):
        return self._all("SELECT * FROM payments WHERE invoice_id = ? ORDER BY date, id",
                         (invoice_id,))

    def delete_payment(self, pid):
        self._run("DELETE FROM payments WHERE id = ?", (pid,))

    # ----------------------------------------------------------- expenses
    def expenses(self, date_from="0000-01-01", date_to="9999-12-31", search=""):
        like = f"%{search.strip()}%"
        return self._all("SELECT * FROM expenses WHERE date BETWEEN ? AND ? "
                         "AND (category LIKE ? OR description LIKE ?) ORDER BY date DESC, id DESC",
                         (date_from, date_to, like, like))

    def expense_categories(self):
        return [r["category"] for r in self._all(
            "SELECT DISTINCT category FROM expenses WHERE category <> '' ORDER BY category")]

    def save_expense(self, data, eid=None):
        amount = B.to_number(data.get("amount"), "Amount")
        if amount <= 0:
            raise ValueError("Amount must be more than zero.")
        vals = (data["date"], data.get("category", "").strip(), data.get("description", "").strip(),
                B.r2(amount), data.get("mode", "Cash"))
        if eid:
            self._run("UPDATE expenses SET date=?, category=?, description=?, amount=?, mode=? "
                      "WHERE id=?", vals + (eid,))
            return eid
        return self._run("INSERT INTO expenses(date, category, description, amount, mode) "
                         "VALUES (?, ?, ?, ?, ?)", vals)

    def delete_expense(self, eid):
        self._run("DELETE FROM expenses WHERE id = ?", (eid,))

    # ---------------------------------------------------------- dashboard
    def summary(self, date_from, date_to):
        def scalar(sql, args=()):
            return self.conn.execute(sql, args).fetchone()[0] or 0

        return {
            "sales": scalar("SELECT SUM(total) FROM invoices WHERE date BETWEEN ? AND ?",
                            (date_from, date_to)),
            "invoice_count": scalar("SELECT COUNT(*) FROM invoices WHERE date BETWEEN ? AND ?",
                                    (date_from, date_to)),
            "received": scalar("SELECT SUM(amount) FROM payments WHERE date BETWEEN ? AND ?",
                               (date_from, date_to)),
            "expenses": scalar("SELECT SUM(amount) FROM expenses WHERE date BETWEEN ? AND ?",
                               (date_from, date_to)),
            "outstanding": B.r2(scalar("SELECT SUM(total) FROM invoices")
                                - scalar("SELECT SUM(amount) FROM payments")),
        }

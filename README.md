# BillBook

A small Windows desktop app for GST billing and simple record keeping. It works offline,
needs no login, and keeps everything in one file.

**User manual and video guide:** open [docs/index.html](docs/index.html) in your browser. It has the
install steps, a clickable tour of every screen, and a narrated video with subtitles
([docs/video/BillBook_guide.mp4](docs/video/BillBook_guide.mp4)).

## Start it

**From the desktop icon:** double-click **BillBook** on your desktop, or find it in the Start
menu. To make that icon, double-click **create_shortcut.bat** once.

**From a script:** double-click **run.bat**, or in a terminal run `python main.py`
(needs Python 3.10+; nothing else to install).

**As a program file:** double-click **build_exe.bat** once to make `dist\BillBook.exe`, a single
file with the BillBook icon that runs on any Windows PC without Python. Run
**create_shortcut.bat** again afterwards so the desktop icon opens the .exe.

First time: open **Settings**, enter your business name, GSTIN, **state** (this decides
CGST+SGST vs IGST), bank details and invoice prefix.

## What's inside

| Screen | What you do there |
|---|---|
| Dashboard | Month's sales, receipts, expenses; total outstanding; who owes you; export this month to Excel |
| New invoice (Ctrl+N) | Bill a customer: items, HSN, qty, rate, discount %, GST %. Ctrl+S save, Ctrl+P save & print |
| Invoices (Ctrl+I) | Register by date / status; view-print, edit, record payment, payment history, delete. **PDF** / **Excel** for the selected bill; **Export Excel** (register + every bill line) and **All as PDFs** for the list shown; CSV |
| Customers | Party list with GSTIN, state and running balance |
| Items | Products / services with HSN, unit, rate, GST % (auto-fill on bills) |
| Expenses (Ctrl+E) | Expense book with category and payment mode; Excel or CSV export |
| Settings | Business details, invoice numbering, theme, backup, saved invoice PDFs |

Printing opens an A4 invoice in your browser. PDFs are made with Microsoft Edge (or Chrome),
which Windows already has, and Excel files are written directly: nothing extra to install.

Themes: **Teal Ledger** (default), **Indigo Night** (dark), **Rosewood**. Switch from the dots at
the bottom of the side menu or in Settings.

## Your data

`Documents\BillBook\billbook.db` holds every invoice, customer, item, payment and expense.
Each time you save an invoice, a PDF copy is also filed in `Documents\BillBook\Invoices\<year-month>`
(**Settings → Invoice PDFs folder**). Printed pages go to `Documents\BillBook\prints`.

Use **Settings → Back up now** regularly and keep the copy somewhere else (USB / cloud drive).
To restore, close the app and copy a backup over `billbook.db`.

## Code

```
main.py              entry point
billbook/app.py      Tkinter screens
billbook/theme.py    the three themes
billbook/billing.py  GST maths, rupee formatting, amount in words, dates
billbook/db.py       SQLite storage
billbook/printing.py printable HTML invoice
billbook/export.py   PDF (via Edge/Chrome headless) and .xlsx writer
billbook/assets/     app icon (regenerate with: python tools/make_icon.py)
tools/make_icon.py   draws the icon
build_exe.bat        makes dist\BillBook.exe
create_shortcut.bat  desktop + Start menu icon
run.bat              start with Python, no console window
```

## Daily backup of the code to GitHub

A Windows scheduled task, **BillBook daily push**, runs `tools\daily_push.ps1` every day at 7 PM
(or at the next start-up if the PC was off). It commits any changes in this folder and pushes them
to https://github.com/neha24-code/billingApp. It logs to `tools\daily_push.log`. Turn it off in
Task Scheduler, or with: `Unregister-ScheduledTask "BillBook daily push"`.
Your invoice data (`Documents\BillBook`) is not in this folder and is never uploaded.

#!/usr/bin/env python3
"""
Semi-monthly invoice generator for Dan Fox consulting invoices.

Creates clean, print-ready HTML invoices. Open the generated .html file in a
browser and print/save as PDF.

Usage examples:
    python make_invoice.py --date 2026-06-01
    python make_invoice.py --start 2026-06-01 --end 2026-12-15
    python make_invoice.py --year 2026

No external packages required.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import Iterable


# -------------------------
# EDIT THESE SETTINGS
# -------------------------

CONSULTANT_NAME = "Dan Fox"
CONSULTANT_ADDRESS = "1766 N Highway 1 PO Box 176"
CONSULTANT_PHONE = "(510) 612-0664"
CONSULTANT_EMAIL = "theghosthammer@gmail.com"
REMITTANCE_NOTE = "ACH remittance routing: 121000358 checking account: 0554201880"

BILL_TO_NAME = "The True Life Companies, LLC"
BILL_TO_ADDRESS = "12647 Alcosta Blvd., Suite 470\nSan Ramon, CA 94583"
BILL_TO_ATTENTION = "Attn: Scott Menard / Accounts Payable"

CONTRACT_EFFECTIVE_DATE = date(2026, 6, 11)
MONTHLY_RETAINER = Decimal("16000.00")
INSTALLMENT_AMOUNT = Decimal("8000.00")
UNPAID_TRACKING_START = date(2026, 6, 1)
PAID_STATE_FILE = Path(__file__).resolve().with_name("paid_invoices.json")

DEFAULT_TERMS = "Due upon receipt / payable per Consultancy Agreement."
OUTPUT_DIR = Path(__file__).resolve().parent / "invoices"


# -------------------------
# INVOICE LOGIC
# -------------------------

@dataclass
class Invoice:
    invoice_date: date
    due_date: date
    invoice_number: str
    description: str
    amount: Decimal


@dataclass(frozen=True)
class UnpaidInvoice:
    due_date: date
    invoice_number: str
    amount: Decimal


@dataclass(frozen=True)
class PaidInvoice:
    due_date: date
    invoice_number: str
    amount: Decimal
    paid_date: date


def money(value: Decimal) -> str:
    return f"${value:,.2f}"


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def invoice_number_for(due_date: date) -> str:
    return f"DF-{due_date:%Y%m%d}"


def semi_monthly_dates(start: date, end: date) -> Iterable[date]:
    """Yield the 1st and 15th dates between start and end, inclusive."""
    current = date(start.year, start.month, 1)
    while current <= end:
        for day in (1, 15):
            try:
                d = date(current.year, current.month, day)
            except ValueError:
                continue
            if start <= d <= end:
                yield d

        # Advance one month.
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)


def installment_label(due_date: date) -> str:
    if due_date.day == 1:
        part = "First semi-monthly"
    elif due_date.day == 15:
        part = "Second semi-monthly"
    else:
        part = "Semi-monthly"
    return f"{part} consulting retainer installment for {due_date:%B %Y}"


def make_invoice(due_date: date, invoice_date: date | None = None) -> Invoice:
    if invoice_date is None:
        invoice_date = due_date

    description = (
        f"{installment_label(due_date)} under Consultancy Agreement effective "
        f"{CONTRACT_EFFECTIVE_DATE:%B} {CONTRACT_EFFECTIVE_DATE.day}, {CONTRACT_EFFECTIVE_DATE:%Y}. Services include ERP/CRM/procurement "
        "systems development, dashboards, financial/proforma analysis, and related "
        "internal consulting support."
    )

    return Invoice(
        invoice_date=invoice_date,
        due_date=due_date,
        invoice_number=invoice_number_for(due_date),
        description=description,
        amount=INSTALLMENT_AMOUNT,
    )


def nl2br(text: str) -> str:
    return "<br>".join(escape(line) for line in text.splitlines())


def load_paid_invoices(state_file: Path = PAID_STATE_FILE) -> dict[str, date]:
    if not state_file.exists():
        return set()

    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()

    paid = data.get("paid_invoices", {})
    if isinstance(paid, dict):
        result = {}
        for invoice_number, paid_date in paid.items():
            try:
                result[str(invoice_number)] = parse_date(str(paid_date))
            except ValueError:
                continue
        return result

    # Read the previous format so existing paid records are not lost. They
    # have no known payment date, so use the invoice due date as a fallback.
    old_paid = data.get("paid_invoice_numbers", [])
    return {str(invoice_number): UNPAID_TRACKING_START for invoice_number in old_paid}


def save_paid_invoices(
    paid_invoices: dict[str, date],
    state_file: Path = PAID_STATE_FILE,
) -> None:
    state_file.write_text(
        json.dumps(
            {"paid_invoices": {number: paid_date.isoformat() for number, paid_date in sorted(paid_invoices.items())}},
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )


def prior_invoices_before(due_date: date) -> list[UnpaidInvoice]:
    if due_date <= UNPAID_TRACKING_START:
        return []

    return [
        UnpaidInvoice(due_date=d, invoice_number=invoice_number_for(d), amount=INSTALLMENT_AMOUNT)
        for d in semi_monthly_dates(UNPAID_TRACKING_START, due_date)
        if d < due_date
    ]


def prompt_for_paid_invoices(unpaid_invoices: list[UnpaidInvoice]) -> dict[str, date]:
    if not unpaid_invoices:
        return set()

    try:
        import tkinter as tk
        from tkinter import messagebox
    except Exception:
        return set()

    root = tk.Tk()
    root.title("Mark Paid Invoices")
    root.resizable(False, False)

    tk.Label(
        root,
        text="Check any prior invoices that have been paid.",
        anchor="w",
    ).pack(fill="x", padx=12, pady=8)

    frame = tk.Frame(root, padx=12, pady=6)
    frame.pack(fill="both", expand=True)

    selected: dict[str, tuple[tk.BooleanVar, tk.StringVar]] = {}
    for row, unpaid in enumerate(unpaid_invoices):
        var = tk.BooleanVar(value=False)
        paid_date = tk.StringVar(value="")
        selected[unpaid.invoice_number] = (var, paid_date)
        label = f"{unpaid.due_date:%m/%d/%Y}  {unpaid.invoice_number}  {money(unpaid.amount)}"
        tk.Checkbutton(frame, text=label, variable=var, anchor="w").grid(
            row=row,
            column=0,
            sticky="w",
            pady=2,
        )
        tk.Label(frame, text="Paid date (YYYY-MM-DD):").grid(row=row, column=1, padx=(12, 4))
        tk.Entry(frame, textvariable=paid_date, width=12).grid(row=row, column=2)

    checked_invoices: dict[str, date] = {}

    def save_and_close() -> None:
        try:
            for invoice_number, (var, paid_date) in selected.items():
                if var.get():
                    checked_invoices[invoice_number] = parse_date(paid_date.get().strip())
        except ValueError:
            messagebox.showerror("Invalid paid date", "Paid dates must use YYYY-MM-DD.", parent=root)
            return
        root.destroy()

    def continue_without_changes() -> None:
        root.destroy()

    buttons = tk.Frame(root, padx=12, pady=12)
    buttons.pack(fill="x")
    tk.Button(buttons, text="Save and Generate", command=save_and_close).pack(side="right")
    tk.Button(buttons, text="Skip", command=continue_without_changes).pack(side="right", padx=8)

    root.protocol("WM_DELETE_WINDOW", continue_without_changes)
    root.update_idletasks()

    try:
        root.eval(f"tk::PlaceWindow {root.winfo_toplevel()} center")
    except tk.TclError:
        pass

    root.mainloop()

    return checked_invoices


def render_prior_invoices_html(unpaid_invoices: list[UnpaidInvoice], paid_invoices: list[PaidInvoice]) -> str:
    if not unpaid_invoices and not paid_invoices:
        return ""

    rows = []
    unpaid_total = Decimal("0.00")
    rows = []
    for unpaid in unpaid_invoices:
        unpaid_total += unpaid.amount
        rows.append(
            "<tr>"
            f"<td>{unpaid.due_date:%B %d, %Y}</td>"
            f"<td>{escape(unpaid.invoice_number)}</td>"
            "<td>Unpaid</td>"
            f"<td class=\"right\">{money(unpaid.amount)}</td>"
            "</tr>"
        )
    for paid in paid_invoices:
        rows.append(
            '<tr class="paid-row">'
            f"<td>{paid.due_date:%B %d, %Y}</td>"
            f"<td>{escape(paid.invoice_number)}</td>"
            f"<td>Paid {paid.paid_date:%B %d, %Y}</td>"
            f"<td class=\"right\">{money(paid.amount)}</td>"
            "</tr>"
        )

    rows_html = "\n".join(rows)
    return f"""
    <div class="section">
        <div class="label">Prior Invoices (excluding current invoice)</div>
        <table class="unpaid-table">
            <thead>
                <tr>
                    <th>Due Date</th>
                    <th>Invoice #</th>
                    <th>Status</th>
                    <th class="right">Amount</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
                <tr class="total-row">
                    <td colspan="3" class="right">Prior Balance Due</td>
                    <td class="right">{money(unpaid_total)}</td>
                </tr>
            </tbody>
        </table>
    </div>
"""


def render_html(inv: Invoice, unpaid_invoices: list[UnpaidInvoice] | None = None, paid_invoices: list[PaidInvoice] | None = None) -> str:
    total = inv.amount
    unpaid_invoices = unpaid_invoices or []
    paid_invoices = paid_invoices or []
    total += sum((item.amount for item in unpaid_invoices), Decimal("0.00"))
    prior_html = render_prior_invoices_html(unpaid_invoices, paid_invoices)

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Invoice {escape(inv.invoice_number)}</title>
<style>
    body {{
        font-family: Arial, Helvetica, sans-serif;
        margin: 40px;
        color: #222;
        font-size: 13px;
    }}
    .top {{
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 32px;
    }}
    h1 {{
        margin: 0;
        font-size: 24px;
        letter-spacing: 1px;
    }}
    .meta {{
        text-align: right;
        line-height: 1.6;
    }}
    .section {{
        margin-top: 22px;
        margin-bottom: 22px;
    }}
    .label {{
        font-weight: bold;
        margin-bottom: 6px;
    }}
    table {{
        width: 100%;
        border-collapse: collapse;
        margin-top: 18px;
    }}
    th {{
        text-align: left;
        border-bottom: 2px solid #333;
        padding: 8px 6px;
    }}
    td {{
        border-bottom: 1px solid #bbb;
        padding: 10px 6px;
        vertical-align: top;
    }}
    .right {{
        text-align: right;
    }}
    .total-row td {{
        border-bottom: none;
        font-weight: bold;
        font-size: 15px;
    }}
    .notes {{
        margin-top: 30px;
        line-height: 1.5;
    }}
    .small {{
        color: #555;
        font-size: 12px;
    }}
    @media print {{
        body {{ margin: 0.5in; }}
    }}
</style>
</head>
<body>
    <div class="top">
        <div>
            <h1>INVOICE</h1>
            <div class="section">
                <div class="label">From</div>
                <div>{escape(CONSULTANT_NAME)}<br>
                {nl2br(CONSULTANT_ADDRESS)}<br>
                {escape(CONSULTANT_PHONE)}<br>
                {escape(CONSULTANT_EMAIL)}</div>
            </div>
        </div>
        <div class="meta">
            <div><strong>Invoice #:</strong> {escape(inv.invoice_number)}</div>
            <div><strong>Invoice Date:</strong> {inv.invoice_date:%B %d, %Y}</div>
            <div><strong>Due Date:</strong> {inv.due_date:%B %d, %Y}</div>
            <div><strong>Terms:</strong> {escape(DEFAULT_TERMS)}</div>
        </div>
    </div>

    <div class="section">
        <div class="label">Bill To</div>
        <div>{escape(BILL_TO_NAME)}<br>
        {nl2br(BILL_TO_ADDRESS)}<br>
        {escape(BILL_TO_ATTENTION)}</div>
    </div>

    <table>
        <thead>
            <tr>
                <th>Description</th>
                <th class="right">Amount</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>{escape(inv.description)}</td>
                <td class="right">{money(inv.amount)}</td>
            </tr>
            <tr class="total-row">
                <td class="right">Total Due</td>
                <td class="right">{money(total)}</td>
            </tr>
        </tbody>
    </table>
    {prior_html}

    <div class="notes">
        <div class="label">Remittance</div>
        <div>{escape(REMITTANCE_NOTE)}</div>
        <p class="small">Expenses, if any, should be reimbursed separately with supporting documentation unless otherwise directed by Accounts Payable.</p>
    </div>
</body>
</html>
"""


def write_invoice(
    inv: Invoice,
    output_dir: Path,
    unpaid_invoices: list[UnpaidInvoice] | None = None,
    paid_invoices: list[PaidInvoice] | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"Invoice_{inv.invoice_number}.html"
    path.write_text(render_html(inv, unpaid_invoices, paid_invoices), encoding="utf-8")
    return path


def current_semi_monthly_date(today: date | None = None) -> date:
    today = today or date.today()
    due_day = 15 if today.day >= 15 else 1
    return date(today.year, today.month, due_day)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create semi-monthly consulting invoices.")
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument("--auto", action="store_true", help="Generate for current cycle date (1st or 15th). Default when no date flags are provided")
    group.add_argument("--date", help="Single due date, e.g. 2026-06-01")
    group.add_argument("--year", type=int, help="Generate invoices for a full calendar year")
    group.add_argument("--start", help="Start due date for a range, e.g. 2026-06-01")
    parser.add_argument("--end", help="End due date for --start range, e.g. 2026-12-15")
    parser.add_argument("--invoice-date", help="Override invoice date for a single invoice, e.g. 2026-06-02")
    parser.add_argument("--no-paid-popup", action="store_true", help="Skip the paid-invoice checkbox popup")
    parser.add_argument("--out", default=str(OUTPUT_DIR), help="Output folder")

    args = parser.parse_args()
    output_dir = Path(args.out)

    if args.end and not args.start:
        parser.error("--end can only be used with --start")
    if args.invoice_date and not args.date:
        parser.error("--invoice-date can only be used with --date")

    paid_invoices = load_paid_invoices()

    def write_with_unpaid(inv: Invoice, show_paid_popup: bool = False) -> Path:
        nonlocal paid_invoices
        prior_invoices = prior_invoices_before(inv.due_date)
        unpaid = [item for item in prior_invoices if item.invoice_number not in paid_invoices]
        paid = [PaidInvoice(item.due_date, item.invoice_number, item.amount, paid_invoices[item.invoice_number]) for item in prior_invoices if item.invoice_number in paid_invoices]
        if show_paid_popup and not args.no_paid_popup:
            newly_paid = prompt_for_paid_invoices(unpaid)
            if newly_paid:
                paid_invoices.update(newly_paid)
                save_paid_invoices(paid_invoices)
                unpaid = [item for item in prior_invoices if item.invoice_number not in paid_invoices]
                paid = [PaidInvoice(item.due_date, item.invoice_number, item.amount, paid_invoices[item.invoice_number]) for item in prior_invoices if item.invoice_number in paid_invoices]

        return write_invoice(inv, output_dir, unpaid, paid)

    if args.date:
        due_date = parse_date(args.date)
        invoice_date = parse_date(args.invoice_date) if args.invoice_date else due_date
        paths = [write_with_unpaid(make_invoice(due_date, invoice_date), show_paid_popup=True)]

    elif args.year:
        start = date(args.year, 1, 1)
        end = date(args.year, 12, 15)
        paths = [write_with_unpaid(make_invoice(d)) for d in semi_monthly_dates(start, end)]

    elif args.start:
        if not args.end:
            parser.error("--end is required when using --start")
        start = parse_date(args.start)
        end = parse_date(args.end)
        paths = [write_with_unpaid(make_invoice(d)) for d in semi_monthly_dates(start, end)]

    else:
        due_date = current_semi_monthly_date()
        paths = [write_with_unpaid(make_invoice(due_date, due_date), show_paid_popup=True)]

    for path in paths:
        print(f"Created {path}")


if __name__ == "__main__":
    main()

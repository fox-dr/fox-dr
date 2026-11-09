# Invoice generator

The generated invoice script is `scripts/generated/make_invoice.py`.

## Normal workflow

Run the script without date arguments:

```powershell
python invoice/scripts/generated/make_invoice.py
```

The due date is selected automatically from the run date:

- Days 1–14 generate the current month’s `mm/01` invoice.
- Days 15 through the end of the month generate the current month’s `mm/15` invoice.

HTML files are written to `invoice/scripts/generated/invoices`.

## Recording payments

When generating a new invoice, the popup lists prior unpaid invoices. Check the invoice that the bank statement supports as paid and enter the actual payment date in `YYYY-MM-DD` format. The selection is manual and authoritative; the script does not guess or automatically apply payments FIFO.

Paid invoices remain visible in the generated HTML with their paid date. All prior invoices remain documented: paid amounts are excluded from `Total Due`, while unpaid amounts remain included in the prior balance due.

Payment records are stored in `scripts/generated/paid_invoices.json`. Do not delete prior records unless correcting the payment history intentionally.

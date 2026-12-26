# Lune

GST billing for Indian businesses: invoices, payments, and the figures for GSTR-1.

Flask and MongoDB on the server, plain HTML, CSS and JavaScript in the browser. There is no build step.

## Run it

You need Python 3.11 or newer, and MongoDB running on this computer.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows. On macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

On a Mac, AirPlay often uses port 5000. Start it with `PORT=5001 .venv/bin/python app.py` and open port 5001 instead.

Open <http://127.0.0.1:5000>. The server also serves the website, so the old second server on port 5500 is not needed.

Settings are optional on your own computer. To change them, copy `backend/.env.example` to `backend/.env`.

## What it does

- **Documents:** tax invoice, bill of supply, credit note, debit note, delivery challan (Rule 55), quotation, proforma
- **Challan to invoice:** make an invoice from a challan, or bill several challans on one invoice. The challan numbers are printed on it, and a challan cannot be billed twice
- **Tax:** CGST with SGST or UTGST, IGST, cess, discounts per item or on the whole invoice (% or ₹), GST-inclusive rates, reverse charge, exports and SEZ with IGST or under LUT, nil-rated and exempt items, composition scheme
- **Checks before issue (CGST Rule 46):** GSTIN check digit, HSN/SAC length, place of supply, buyer address, 16-character numbers, required declarations
- **Numbering:** consecutive for each document type and financial year. Issued documents are locked and can only be cancelled or corrected with a note
- **Payments:** part payments, TDS deducted, outstanding by invoice and by customer, ageing, UPI QR code
- **Reports:** dashboard, GSTR-1 tables, HSN summary, GSTR-3B outward supplies, sales register, CSV files
- **PDF:** real text, with original, duplicate and triplicate copies

## What it does not do

- It does not connect to the GST portal, the e-invoice portal (IRP) or the e-way bill portal. You register there and paste the IRN or e-way bill number into the invoice.
- It does not track purchases or input tax credit, so it cannot give the net GST payable.
- The CSV files are for checking and for your accountant. They are not in the portal's upload format.
- Rates and limits are in `backend/utils/gst.py`. Update them when the GST Council changes them, and check returns with an accountant before filing.

## Before you put it online

1. Set `SECRET_KEY`, `MONGO_URI` (with a password) and `APP_URL` in the environment.
2. Serve it over HTTPS behind a proxy, and set `TRUSTED_PROXIES` to match.
3. Fill in the `SMTP_` settings. Until then, password reset and emailing invoices stay off.
4. Turn on automatic database backups. GST records must be kept for years. **Settings > Backup** also downloads one account's data as a file.

## Bills from the first version

They stay in the database unchanged and open as they were saved. You can print them, record payments on them, cancel them, or copy them to a new invoice. People need to log in again once, and new passwords need 8 characters.

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

The tests need MongoDB. They use a separate database called `lune_test` and delete it afterwards.

## Code

```text
backend/app.py                    starts the server
backend/config/                   settings, database and indexes
backend/middleware/               passwords, login, rate limits
backend/models/bill_model.py      documents, balances, numbering, old bills
backend/routes/                   the API
backend/utils/gst.py              all GST rules and tax arithmetic
backend/utils/generate_invoice.py the PDF
frontend/index.html               public page
frontend/app.html, js/, css/      the app
```

Schibsted Grotesk is used under the SIL Open Font License. `frontend/vendor/qrcode.js` is qrcode-generator, under the MIT licence.

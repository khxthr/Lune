# LUNE - Billing & Invoice System

A modern, dark-themed billing and invoice generation system built for creating professional GST invoices with real-time calculations.

---

## Features

- Create and manage invoices
- Add multiple items dynamically
- Real-time calculation of:
	- Subtotal
	- CGST and SGST
	- Grand Total
- Amount in words generation
- GST support:
	- Company GST No
	- Customer GST No
- Invoice preview
- Print invoice
- Download invoice as PDF
- Modern dark UI (SaaS style)

---

## Tech Stack

### Frontend
- HTML5
- CSS3
- JavaScript (Vanilla)

### Backend
- Python (Flask)
- MongoDB

---

## Project Structure

```text
LUNE/
├── backend/
│   ├── app.py
│   ├── requirements.txt
│   ├── controllers/
│   ├── models/
│   ├── routes/
│   └── utils/
├── frontend/
│   ├── index.html
│   ├── script.js
│   ├── style.css
│   ├── pages/
│   ├── js/
│   └── css/
└── database/
```

---

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/your-username/lune-billing-system.git
cd lune-billing-system
```

### 2. Set up the backend

```bash
cd backend
python -m venv .venv
```

Activate virtual environment:

- Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

- macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables (optional but recommended)

The backend reads these variables:

- `SECRET_KEY` (default: `your-secret-key-change-in-production`)
- `MONGO_URI` (default: `mongodb://localhost:27017/lune_db`)
- `JWT_EXPIRATION_HOURS` (default: `24`)

Example (Windows PowerShell):

```powershell
$env:SECRET_KEY = "replace-with-strong-secret"
$env:MONGO_URI = "mongodb://localhost:27017/lune_db"
$env:JWT_EXPIRATION_HOURS = "24"
```

### 4. Start MongoDB

Make sure MongoDB is running locally on `mongodb://localhost:27017`.

### 5. Run the backend API

From the `backend` folder:

```bash
python app.py
```

Backend runs at:

- `http://127.0.0.1:5000`
- Health check: `http://127.0.0.1:5000/api/health`

### 6. Run the frontend

From the project root:

```bash
cd frontend
python -m http.server 5500
```

Open:

- `http://127.0.0.1:5500/index.html`

The frontend is configured to call the backend at:

- `http://127.0.0.1:5000/api`

---

## API Endpoints

### Auth

- `POST /api/signup`
- `POST /api/login`
- `POST /api/reset-password`

### Bills

- `POST /api/bills`
- `GET /api/bills`
- `GET /api/bills/<bill_id>`
- `PUT /api/bills/<bill_id>`
- `DELETE /api/bills/<bill_id>`
- `GET /api/bills/filter?company=&customer=`

---

## Usage Flow

1. Register a new account or log in.
2. Create an invoice by entering company/customer details and items.
3. Review real-time totals including GST.
4. Save and manage invoices from history.
5. Preview, print, or download invoice as PDF.

---

## Notes

- JWT authentication is used for protected bill endpoints.
- Bills are scoped per authenticated user.
- CORS is enabled for `/api/*` routes.

---

## License

Add your preferred license here (for example, MIT).

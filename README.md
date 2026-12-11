# MediStock Intelligence – Pharmacy Stock Monitoring and Management System

A practical, responsive web-based **Computer Science Diploma Mini Project** built with **Python (Flask)**, **MySQL (Flask-SQLAlchemy + PyMySQL)**, **Bootstrap 5**, **Chart.js**, **OpenCV + Tesseract OCR**, **html5-qrcode**, **OpenPyXL**, and **ReportLab**.

## Key Features
- **Admin Authentication**: Secure password hashing (Werkzeug), Flask-Login sessions, protected routes, CLI admin setup (`scripts/create_admin.py`).
- **Live MySQL Dashboard**: Total products, available usable stock, low-stock count, near-expiry count, expired count, today's sales, recent inward/outward/alerts, and 4 interactive Chart.js charts.
- **Smart Product Registration (3 Modes)**:
  1. **Manual Entry** with duplicate prevention (barcode & name+pack check) and image upload.
  2. **Barcode Scanner**: Live mobile/laptop camera (`html5-qrcode`), barcode image upload (OpenCV), and manual fallback searching local MySQL database.
  3. **Medicine Packaging OCR**: OpenCV preprocessing + Tesseract OCR extracting printed text into an editable confirmation form without inventing missing values.
- **Batch-Wise Inventory & Expiry Monitoring**: Separate batches per product with 30/60/90-day & Expired classification; blocks expired or quarantined batches from sale.
- **Stock Inward, Outward & Adjustments**: Full movement audit trail (`INWARD`, `SALE`, `DAMAGED`, `EXPIRED`, `ADJUSTMENT`). Only `Sold` contributes to sales revenue.
- **FEFO Sales Management**: First Expiry, First Out automatic batch selection, daily & product-wise sales summaries.
- **Low Stock & Reorder Suggestions**: Configurable formula `Reorder Qty = Desired Target Stock - Current Usable Stock - Stock Already on Order`.
- **9 Exportable Reports**: Product, Current Stock, Low Stock, Expiry, Expired Product, Sales, Stock Inward, Stock Outward, and Batch-Wise Stock with Date/Product/Category filters + **PDF** & **Excel** export.
- **4 Notification Channels**: CMD Terminal, Email (SMTP), WhatsApp Business Cloud API, and SMS Gateway API with Test Mode, channel toggles, duplicate prevention, and error logging.

---

## Quick Start (Windows CMD)

### 1. Prerequisites
1. **Python 3.10+**
2. **MySQL Server 8.0** running on `localhost:3306` (can be managed via MySQL Workbench 8.0)
3. **Tesseract OCR** (optional, required only for photo OCR): `C:\Program Files\Tesseract-OCR\tesseract.exe`

### 2. Virtual Environment & Package Installation
```cmd
cd C:\project_vedant\MediStock_Intelligence
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure `.env`
Copy `.env.example` to `.env` and set `DB_USER`, `DB_PASSWORD`, `DB_HOST=localhost`, `DB_PORT=3306`, `DB_NAME=medistock_db`, `SECRET_KEY`, and optional Email/WhatsApp/SMS credentials.

### 4. Initialize MySQL Database, Admin Account & Sample Data
```cmd
python scripts\setup_db.py
python scripts\create_admin.py
python scripts\seed_sample_data.py
```

### 5. Run the Application
```cmd
python app.py
```
Open `http://127.0.0.1:5000` in your desktop or mobile browser (on the same Wi-Fi, open `http://<YOUR-PC-IP>:5000`).

### 6. Run Automated Tests
```cmd
pytest -v
```

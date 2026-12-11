# MediStock Intelligence – Complete Student Project Documentation
**(Computer Science Diploma Mini Project – MySQL Backend)**

---

## 1. Abstract & Problem Statement
Retail medical stores and small pharmacies often rely on paper registers or basic spreadsheets to track medicine stocks. This leads to:
- Accidental sale of expired medicines
- Manual effort checking batch-wise expiry dates
- Frequent stock-outs of fast-moving medicines or over-ordering
- Difficulty generating filtered inventory and sales reports

**MediStock Intelligence** solves these problems with an easy-to-use, responsive web application backed by **Python Flask** and **MySQL**.

---

## 2. Objectives
1. Maintain an accurate digital catalog of medicines with duplicate prevention.
2. Provide three registration methods: Manual Entry, Barcode Scanning, and Medicine Photo OCR (OpenCV + Tesseract).
3. Track inventory batch-wise with manufacturing dates, expiry dates, MRP, purchase price, and selling price.
4. Enforce **FEFO (First Expiry, First Out)** during sales and block expired or quarantined batches from being sold.
5. Automatically classify near-expiry batches (30/60/90 days), identify low-stock items, and suggest reorder quantities using a transparent deterministic formula.
6. Export 9 management reports in **PDF (ReportLab)** and **Excel (OpenPyXL)** formats.
7. Trigger stock & expiry alerts via **CMD Terminal, Email (SMTP), WhatsApp Business Cloud API, and SMS Gateway API** with Test Mode and deduplication.

---

## 3. System Architecture & Technology Stack

| Layer | Technology |
|---|---|
| Backend Framework | Python 3.x, Flask, Flask-Login, Werkzeug |
| Database | MySQL 8.0 (`medistock_db`), Flask-SQLAlchemy, PyMySQL |
| Frontend UI | HTML5, CSS3, Bootstrap 5, Bootstrap Icons, JavaScript |
| Charts & Scanning | Chart.js, `html5-qrcode` (Browser Camera), OpenCV BarcodeDetector |
| OCR Engine | OpenCV preprocessing + Tesseract OCR (`pytesseract`) |
| Reports | ReportLab (PDF), OpenPyXL (Excel) |
| Testing | Pytest |

---

## 4. Complete Windows CMD Setup Guide

### Step 1: Create Project Folders (Windows CMD)
```cmd
mkdir C:\project_vedant\MediStock_Intelligence
cd C:\project_vedant\MediStock_Intelligence
mkdir app\database app\models app\routes app\services app\notifications app\utils
mkdir app\static\css app\static\js app\static\img app\uploads\products app\uploads\ocr
mkdir app\templates\auth app\templates\dashboard app\templates\products app\templates\batches
mkdir app\templates\stock app\templates\monitoring app\templates\sales app\templates\reports
mkdir app\templates\notifications app\templates\settings
mkdir scripts reports tests docs presentation
```

### Step 2: Create Virtual Environment & Install Packages
```cmd
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### Step 3: MySQL Setup Instructions (Windows)
1. Start **MySQL Server 8.0** (verify in Services or MySQL Workbench 8.0 on `localhost:3306`).
2. Create `.env` from `.env.example`:
   ```cmd
   copy .env.example .env
   ```
   Update `DB_USER`, `DB_PASSWORD`, `DB_HOST=localhost`, `DB_PORT=3306`, `DB_NAME=medistock_db`.
3. Create database `medistock_db`, all 10 tables, and default settings:
   ```cmd
   python scripts\setup_db.py
   ```
4. Create the Admin account (password is entered securely via prompt, never hardcoded):
   ```cmd
   python scripts\create_admin.py
   ```
5. (Optional) Seed sample pharmacy products, batches, sales, and alerts:
   ```cmd
   python scripts\seed_sample_data.py
   ```

### Step 4: Run the Application
```cmd
python app.py
```
Visit `http://127.0.0.1:5000` in Chrome/Edge on laptop or mobile.

---

## 5. Folder & Module Breakdown
- `app.py` — Application entry point
- `config.py` — Environment-backed configuration (`Config`, `TestConfig`)
- `app/__init__.py` — Flask app factory, blueprint registration, upload routing
- `app/database/mysql.py` — SQLAlchemy & PyMySQL setup, automatic database creation helper, health check
- `app/models/models.py` — 10 relational SQLAlchemy models (`User`, `Product`, `Supplier`, `Batch`, `StockInward`, `StockOutward`, `Sale`, `StockMovement`, `Notification`, `Settings`)
- `app/services/inventory_service.py` — Stock inward/outward, FEFO sales, expiry classification, reorder formula
- `app/services/ocr_service.py` — OpenCV grayscale/CLAHE/Otsu preprocessing + Tesseract extraction
- `app/services/barcode_service.py` — OpenCV barcode/QR decoder + local MySQL lookup
- `app/services/report_service.py` — Data builder + OpenPyXL & ReportLab exporters for 9 reports
- `app/notifications/` — `cmd_notifier.py`, `email_notifier.py`, `whatsapp_notifier.py`, `sms_notifier.py`, `manager.py`
- `app/routes/` — 10 modular blueprints (`auth`, `main`, `products`, `batches`, `stock`, `monitoring`, `sales`, `reports`, `notifications`, `settings`)
- `tests/` — Automated `pytest` suite verifying every module

---

## 6. MySQL Tables (`medistock_db`)
1. `users` — Admin account credentials (hashed passwords)
2. `products` — Medicine master records (`product_code`, `barcode`, `min_stock_level`, etc.)
3. `suppliers` — Medicine distributor contacts
4. `batches` — Batch-wise quantities, prices, `mfg_date`, `expiry_date`, `status` (unique `(product_id, batch_number)`)
5. `stock_inward` — Purchase receipts linked to products, batches, suppliers
6. `stock_outward` — Exits (`Sold`, `Damaged`, `Expired`, `Adjustment`)
7. `sales` — Sales transactions (FEFO-allocated)
8. `stock_movements` — Unified audit ledger (`INWARD`, `SALE`, `DAMAGED`, `EXPIRED`, `ADJUSTMENT`)
9. `notifications` — Multi-channel alert logs & read status
10. `settings` — Pharmacy profile, thresholds, and notification channel toggles

---

## 7. Security & Validation Measures
- Passwords hashed with `werkzeug.security.generate_password_hash`
- All pages protected by `@login_required`
- Server-side input sanitization (`clean_str`), positive integer & decimal validation
- Strict image upload checks (`png`, `jpg`, `jpeg`, `webp`) verified with Pillow `Image.verify()` and 5 MB max limit
- Atomic SQL conditional `UPDATE ... WHERE available_qty >= qty` preventing negative inventory
- Hard block preventing `Expired` or `Quarantined` batches from being sold
- All API keys, DB passwords, and SMTP credentials isolated in `.env`

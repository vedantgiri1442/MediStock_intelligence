# MediStock Intelligence – Installation & Running Steps (Windows + XAMPP)

## 1. Prerequisites
1. **Python 3.10+** installed and added to Windows PATH.
2. **XAMPP** (for MySQL Server on `localhost:3306` and phpMyAdmin).
3. **Tesseract OCR** *(optional, only needed for Product Photo OCR)*: install to `C:\Program Files\Tesseract-OCR\tesseract.exe`.

---

## 2. First-Time Installation (Windows CMD)

Open **Command Prompt (CMD)** inside the project folder:

```cmd
cd C:\project_vedant\MediStock_Intelligence
```

### Step A: Create & Activate Virtual Environment *(optional if packages are installed globally)*
```cmd
python -m venv venv
venv\Scripts\activate
```

### Step B: Install Required Python Packages
```cmd
pip install -r requirements.txt
```

### Step C: Configure `.env`
If `.env` does not exist yet, copy `.env.example` to `.env`:
```cmd
copy .env.example .env
```
Default XAMPP MySQL configuration inside `.env`:
```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=medistock_db
```
*(If your XAMPP MySQL `root` user has a password, fill it after `DB_PASSWORD=`.)*

---

## 3. Database & Admin Setup (XAMPP MySQL)

1. Open **XAMPP Control Panel** and click **Start** on **MySQL** (and **Apache** if you want phpMyAdmin at `http://localhost/phpmyadmin`).
2. Initialize the database and all 10 tables:
   ```cmd
   python scripts\setup_db.py
   ```
   *(If upgrading from older tables, run `python scripts\setup_db.py --reset`.)*
3. Create the Admin login account:
   ```cmd
   python scripts\create_admin.py --username admin --password YourPassword123
   ```
4. *(Optional)* Load sample pharmacy medicines, suppliers, batches, and sales:
   ```cmd
   python scripts\seed_sample_data.py
   ```

---

## 4. Running the Application

Start the Flask server:
```cmd
python app.py
```
*(Or double-click `start_medistock.bat` inside the project folder.)*

Open your browser and go to:
- **On PC/Laptop:** `http://127.0.0.1:5000`
- **On Mobile (same Wi-Fi):** `http://<YOUR-PC-IP>:5000` *(printed in CMD when `app.py` starts)*

Sign in with username **`admin`** and the password you set in Step 3.

---

## 5. Using the Mobile Camera Barcode Scanner
1. Open **Barcode Scanner** (`/products/barcode`) or click **Scan with Camera** on **Record Sale**, **Stock Inward**, **Stock Outward**, **Add Batch**, or **Manual Entry**.
2. **On Mobile:** Tap **Tap to Scan with Mobile Camera (Take Photo)** — opens the rear camera directly over HTTP or HTTPS.
3. **Use Phone as Wireless Scanner for PC:** Scan the **QR code** shown on the PC screen with your phone camera (on the same Wi-Fi); any barcode snapped on the phone automatically fills the form on your PC.
4. *(Optional)* To use continuous live browser video on a mobile phone, run:
   ```cmd
   python app.py --https
   ```

---

## 6. Enabling Live Email & SMS Alerts (Optional)
Email, SMS, and CMD alerts are active by default in **Test Mode** (`NOTIFICATION_TEST_MODE=true`).
To deliver **real emails & SMS**:
1. Add your SMTP and SMS provider credentials in `.env`:
   - `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`
   - `SMS_PROVIDER_URL`, `SMS_API_KEY`, `SMS_SENDER_ID`
2. Go to **Notifications → Notification Settings** (`/notifications/settings`), uncheck **Enable Test Mode**, and click **Save Notification Preferences**.
3. Restart `python app.py`.

---

## 7. Running Automated Tests
```cmd
pytest -v
```

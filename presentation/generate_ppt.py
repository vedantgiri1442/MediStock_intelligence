"""Generate the college presentation PPTX for MediStock Intelligence."""

import os
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt


NAVY = RGBColor(15, 76, 129)
TEAL = RGBColor(13, 148, 136)
DARK = RGBColor(30, 41, 59)
MUTED = RGBColor(100, 116, 139)
WHITE = RGBColor(255, 255, 255)
LIGHT_BG = RGBColor(244, 247, 251)


def _add_header(slide, title_text: str, subtitle_text: str = ""):
    # Top accent bar
    bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(1.15))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.18), Inches(12.0), Inches(0.6))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = title_text
    p.font.size = Pt(26)
    p.font.bold = True
    p.font.color.rgb = WHITE

    if subtitle_text:
        sub_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.72), Inches(12.0), Inches(0.35))
        stf = sub_box.text_frame
        sp = stf.paragraphs[0]
        sp.text = subtitle_text
        sp.font.size = Pt(13)
        sp.font.color.rgb = RGBColor(186, 230, 253)


def _add_bullets(slide, bullets: list, top: float = 1.5, left: float = 0.7, width: float = 11.8):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(5.3))
    tf = box.text_frame
    tf.word_wrap = True
    for idx, item in enumerate(bullets):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(12)
        if isinstance(item, tuple):
            lead, desc = item
            run1 = p.add_run()
            run1.text = f"• {lead}: "
            run1.font.bold = True
            run1.font.size = Pt(18)
            run1.font.color.rgb = NAVY
            run2 = p.add_run()
            run2.text = desc
            run2.font.size = Pt(18)
            run2.font.color.rgb = DARK
        else:
            p.text = f"• {item}"
            p.font.size = Pt(18)
            p.font.color.rgb = DARK


def build_presentation(output_path: str):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Slide 1: Title Slide
    s1 = prs.slides.add_slide(blank_layout)
    bg = s1.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    accent = s1.shapes.add_shape(1, Inches(0), Inches(6.2), Inches(13.333), Inches(1.3))
    accent.fill.solid()
    accent.fill.fore_color.rgb = TEAL
    accent.line.fill.background()

    tb = s1.shapes.add_textbox(Inches(1.0), Inches(1.8), Inches(11.3), Inches(3.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = "MediStock Intelligence"
    p0.font.size = Pt(48)
    p0.font.bold = True
    p0.font.color.rgb = WHITE

    p1 = tf.add_paragraph()
    p1.text = "Pharmacy Stock Monitoring and Management System"
    p1.font.size = Pt(24)
    p1.font.color.rgb = RGBColor(186, 230, 253)
    p1.space_before = Pt(12)

    p2 = tf.add_paragraph()
    p2.text = "Computer Science Diploma / Mini Project Presentation"
    p2.font.size = Pt(18)
    p2.font.color.rgb = WHITE
    p2.space_before = Pt(24)

    fb = s1.shapes.add_textbox(Inches(1.0), Inches(6.5), Inches(11.3), Inches(0.6))
    fp = fb.text_frame.paragraphs[0]
    fp.text = "Tech Stack: Python (Flask) | MySQL (SQLAlchemy + PyMySQL) | Bootstrap 5 | Chart.js | OpenCV + Tesseract OCR"
    fp.font.size = Pt(16)
    fp.font.bold = True
    fp.font.color.rgb = WHITE

    # Slide 2: Introduction & Problem Statement
    s2 = prs.slides.add_slide(blank_layout)
    _add_header(s2, "1. Introduction & Problem Statement", "Why medical shops need smart batch-wise inventory monitoring")
    _add_bullets(s2, [
        ("Manual Register Errors", "Paper registers and basic spreadsheets make batch tracking slow and error-prone."),
        ("Expired Medicine Risk", "Without expiry alerts, expired stock can accidentally remain on retail shelves."),
        ("Stock-Outs & Over-Ordering", "Lack of minimum stock monitoring causes shortages of essential medicines."),
        ("Fragmented Reporting", "Generating daily sales, expiry, and inward/outward summaries manually takes hours."),
        ("Our Solution", "MediStock Intelligence automates batch tracking, FEFO sales, expiry alerts, and PDF/Excel reports."),
    ])

    # Slide 3: Project Objectives
    s3 = prs.slides.add_slide(blank_layout)
    _add_header(s3, "2. Project Objectives", "Practical, student-friendly goals for pharmacy operations")
    _add_bullets(s3, [
        "Eliminate manual inventory work with a clean responsive web interface (Mobile, Laptop, Desktop).",
        "Prevent expired or quarantined medicine batches from ever being sold.",
        "Support 3 registration modes: Manual Entry, Barcode Scanner, and Packaging Photo OCR.",
        "Enforce FEFO (First Expiry, First Out) during product sales.",
        "Monitor 30 / 60 / 90-day expiry windows and calculate deterministic reorder quantities.",
        "Deliver alerts through CMD Terminal, Email, WhatsApp Cloud API, and SMS API.",
    ])

    # Slide 4: Technology Stack
    s4 = prs.slides.add_slide(blank_layout)
    _add_header(s4, "3. Technology Stack", "Modern open-source tools selected for clarity and reliability")
    _add_bullets(s4, [
        ("Backend", "Python 3, Flask Framework, Flask-Login, Werkzeug Password Hashing, python-dotenv"),
        ("Database", "MySQL 8.0 (medistock_db) with Flask-SQLAlchemy ORM & PyMySQL driver"),
        ("Frontend", "HTML5, CSS3, Bootstrap 5, JavaScript, Chart.js 4, html5-qrcode"),
        ("Vision & OCR", "OpenCV (image preprocessing & barcode decoding) + Tesseract OCR (pytesseract)"),
        ("Testing", "Pytest with isolated SQLite in-memory test database"),
    ])

    # Slide 5: System Architecture & Folder Structure
    s5 = prs.slides.add_slide(blank_layout)
    _add_header(s5, "4. Modular Project Architecture", "Clean separation of routes, services, database, notifications, and UI")
    _add_bullets(s5, [
        ("app/database/", "MySQL / SQLAlchemy setup, automatic database bootstrap, and health check"),
        ("app/models/", "10 relational SQLAlchemy models with Foreign Keys, indexes & password hashing"),
        ("app/services/", "Inventory & FEFO logic, OpenCV+OCR parser, Barcode decoder, Report builders"),
        ("app/notifications/", "CMD, SMTP Email, WhatsApp Cloud API, SMS Gateway, and Alert Manager"),
        ("app/routes/", "10 modular Flask Blueprints (Auth, Dashboard, Products, Batches, Stock, Sales, Reports, etc.)"),
        ("app/templates/ & static/", "Responsive Bootstrap 5 sidebar layout, Chart.js charts, camera barcode UI"),
    ])

    # Slide 6: Database Design (MySQL)
    s6 = prs.slides.add_slide(blank_layout)
    _add_header(s6, "5. MySQL Database Design (medistock_db)", "10 normalized relational tables with Foreign Keys & Indexes")
    _add_bullets(s6, [
        ("Master Tables", "users, products (unique product_code & barcode), suppliers, settings"),
        ("Batch Tracking", "batches (unique constraint on product_id + batch_number, indexed expiry_date)"),
        ("Transactions", "stock_inward, stock_outward, sales (unique sale_code), stock_movements"),
        ("Alerts", "notifications (dedup_key, channel, status, error_log, is_read)"),
        ("Data Integrity", "Proper DATE/DATETIME types, foreign keys, and atomic SQL guards against negative stock"),
    ])

    # Slide 7: Smart Product Registration (3 Modes)
    s7 = prs.slides.add_slide(blank_layout)
    _add_header(s7, "6. Smart Product Registration", "Flexible medicine onboarding with duplicate protection")
    _add_bullets(s7, [
        ("A. Manual Entry", "Full form with duplicate check on barcode and product name + pack size."),
        ("B. Barcode Scanner", "Live webcam/mobile camera (html5-qrcode), image upload (OpenCV), and manual fallback searching local MySQL."),
        ("C. Packaging Photo OCR", "OpenCV (grayscale, CLAHE, Otsu threshold) + Tesseract OCR extracts Product Name, Manufacturer, Composition, Batch No, Mfg/Exp Dates, MRP."),
        ("Human-in-the-Loop", "Never invents missing fields—admin reviews and confirms an editable form before saving."),
    ])

    # Slide 8: Batch, Stock & FEFO Sales Management
    s8 = prs.slides.add_slide(blank_layout)
    _add_header(s8, "7. Batch, Stock & FEFO Sales Flow", "Accurate batch-wise inventory and safe dispensing")
    _add_bullets(s8, [
        ("Batch Management", "Existing products receive new stock via Add New Batch or Stock Inward—never duplicate products."),
        ("Stock Inward", "Records supplier, invoice, cost, MRP, selling price, mfg/expiry dates, and movement log."),
        ("Stock Outward", "Supports Sold, Damaged, Expired, and Adjustment; only Sold contributes to sales revenue."),
        ("FEFO Sales", "Automatically selects active non-expired batches with earliest expiry date first."),
        ("Safety Rule", "Expired and Quarantined batches are strictly blocked from sale."),
    ])

    # Slide 9: Expiry Monitoring & Reorder Suggestions
    s9 = prs.slides.add_slide(blank_layout)
    _add_header(s9, "8. Expiry Monitoring & Reorder Formula", "Prevent wastage and avoid medicine shortages")
    _add_bullets(s9, [
        ("Expiry Windows", "Automatically categorizes batches into Expired, <=30 Days, <=60 Days, <=90 Days, and Safe."),
        ("Configurable Thresholds", "Pharmacy owner can set Near-Expiry Period (e.g., 30/60/90 days) and Minimum Stock Level."),
        ("Low Stock Alerts", "Flags products where usable (non-expired, active) stock <= minimum stock level."),
        ("Reorder Formula", "Reorder Quantity = Desired Target Stock - Current Usable Stock - Stock Already on Order."),
        ("No AI Complexity", "100% transparent deterministic math suitable for small medical shops."),
    ])

    # Slide 10: Dashboard, Charts & 9 Reports
    s10 = prs.slides.add_slide(blank_layout)
    _add_header(s10, "9. Interactive Dashboard & 9 Exportable Reports", "Live MongoDB analytics + PDF & Excel downloads")
    _add_bullets(s10, [
        ("6 Dashboard KPIs", "Total Products, Available Stock, Low Stock, Near-Expiry, Expired, Today's Sales (live from MySQL)."),
        ("4 Chart.js Charts", "Sales Overview (7-day), Product Categories, Stock Availability, Batch Expiry Status."),
        ("9 Reports", "Product, Current Stock, Low Stock, Expiry, Expired Product, Sales, Stock Inward, Stock Outward, Batch-Wise."),
        ("Filters & Exports", "Filter by Date Range, Product, and Category; download cleanly in PDF (ReportLab) or Excel (OpenPyXL)."),
    ])

    # Slide 11: Multi-Channel Notification System
    s11 = prs.slides.add_slide(blank_layout)
    _add_header(s11, "10. Multi-Channel Alert & Notification System", "4 channels with Test Mode, deduplication & error logging")
    _add_bullets(s11, [
        ("CMD / Terminal", "Prints formatted alert banners directly in the Python console."),
        ("Email (SMTP)", "Configurable SMTP server & credentials via .env."),
        ("WhatsApp Cloud API", "Integrates with Meta Graph API using Phone Number ID and Access Token in .env."),
        ("SMS Gateway API", "REST API integration with configurable provider URL & API key in .env."),
        ("Reliability Features", "24-hour duplicate alert prevention, channel toggles, Test Mode, and non-blocking error logs."),
    ])

    # Slide 12: Security, Testing & Conclusion
    s12 = prs.slides.add_slide(blank_layout)
    _add_header(s12, "11. Security, Testing & Conclusion", "Reliable, tested, and ready for pharmacy deployment")
    _add_bullets(s12, [
        ("Security", "Werkzeug password hashing, @login_required protection, input sanitization, Pillow image verification, .env secrets."),
        ("Automated Testing", "Comprehensive Pytest test suite covering Auth, Duplicate Checks, FEFO Sales, Expiry Blocking, Reorder, Reports, and Alerts."),
        ("Conclusion", "MediStock Intelligence delivers a complete, practical, mobile-friendly pharmacy stock system tailored for diploma/MCA projects."),
        ("Future Scope", "Barcode label printing, GST invoice PDFs, multi-staff roles, and supplier purchase orders."),
    ])

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    prs.save(output_path)
    print(f"[OK] Presentation saved to: {output_path}")


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "MediStock_Intelligence_Presentation.pptx")
    build_presentation(out)

"""Product management routes: CRUD, Manual Entry, Barcode Scanner, and OCR Registration (MySQL)."""

import io
import os
import secrets
import socket
import threading
from flask import Blueprint, Response, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from app.database.mysql import db
from app.models.models import Batch, Product, StockMovement, Supplier
from app.services.barcode_service import (
    decode_barcode_from_bytes,
    decode_barcode_from_image,
    find_product_by_barcode,
    generate_product_barcode_image,
)
from app.services.inventory_service import (
    classify_batch_expiry,
    get_fefo_batches,
    get_settings,
    get_usable_stock_map,
    record_stock_inward,
)
from app.services.ocr_service import extract_medicine_details
from app.utils.helpers import format_date, generate_code, today_date, to_int_id, utc_now
from app.utils.validators import (
    clean_str,
    parse_date_value,
    parse_non_negative_float,
    parse_positive_int,
    save_uploaded_image,
)

products_bp = Blueprint("products", __name__, url_prefix="/products")

_MOBILE_SCAN_LOCK = threading.Lock()
_MOBILE_SCAN_STATE = {"seq": 0, "barcode": ""}


def _get_bridge_token() -> str:
    token = current_app.config.get("MOBILE_BRIDGE_TOKEN")
    if not token:
        token = secrets.token_urlsafe(16)
        current_app.config["MOBILE_BRIDGE_TOKEN"] = token
    return token


def _is_valid_bridge_request() -> bool:
    if current_user.is_authenticated:
        return True
    supplied = request.values.get("token", "")
    return bool(supplied and secrets.compare_digest(supplied, _get_bridge_token()))


def _get_lan_base_url() -> str:
    scheme = request.scheme or "http"
    port = request.host.split(":")[-1] if ":" in request.host else "5000"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        ip = "127.0.0.1"
    return f"{scheme}://{ip}:{port}"

MEDICINE_CATEGORIES = [
    "Tablets",
    "Capsules",
    "Syrups & Suspensions",
    "Injections",
    "Ointments & Creams",
    "Drops (Eye/Ear/Nasal)",
    "Inhalers",
    "Antibiotics",
    "Pain Relief",
    "Vitamins & Supplements",
    "Surgical & First Aid",
    "Other",
]

MEDICINE_UNITS = ["Strips", "Bottles", "Boxes", "Vials", "Tubes", "Sachets", "Pieces"]


def _check_duplicate_product(product_name: str, pack_size: str, barcode: str, exclude_id: int = None):
    """Prevent accidental duplicate registration by barcode or exact (name + pack_size)."""
    if barcode:
        q = Product.query.filter(Product.barcode == barcode)
        if exclude_id:
            q = q.filter(Product.id != exclude_id)
        existing_bc = q.first()
        if existing_bc:
            return (
                f"A product with barcode '{barcode}' already exists ({existing_bc.product_name}). "
                "Use 'Add New Batch' for new stock."
            )

    q_name = Product.query.filter(
        func.lower(Product.product_name) == product_name.lower(),
        func.lower(func.coalesce(Product.pack_size, "")) == (pack_size or "").lower(),
    )
    if exclude_id:
        q_name = q_name.filter(Product.id != exclude_id)
    existing_np = q_name.first()
    if existing_np:
        return (
            f"Product '{existing_np.product_name}' ({pack_size or 'standard pack'}) already exists. "
            "Use 'Add New Batch' instead."
        )
    return None


@products_bp.route("/")
@login_required
def list_products():
    search = clean_str(request.args.get("q"), 100)
    category = clean_str(request.args.get("category"), 80)
    status_filter = clean_str(request.args.get("status"), 20)

    query = Product.query
    if search:
        like_pat = f"%{search}%"
        query = query.filter(
            or_(
                Product.product_name.ilike(like_pat),
                Product.product_code.ilike(like_pat),
                Product.barcode.ilike(like_pat),
                Product.manufacturer.ilike(like_pat),
                Product.composition.ilike(like_pat),
            )
        )
    if category:
        query = query.filter(Product.category == category)
    if status_filter:
        query = query.filter(Product.status == status_filter)

    products = query.order_by(Product.created_at.desc()).all()
    usable_map = get_usable_stock_map()
    for p in products:
        p.usable_stock = usable_map.get(p.id, 0)

    distinct_cats = [row[0] for row in db.session.query(Product.category).distinct().all() if row[0]]
    categories = sorted(set(MEDICINE_CATEGORIES) | set(distinct_cats))
    return render_template(
        "products/list.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category,
        selected_status=status_filter,
    )


@products_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_product():
    settings = get_settings()
    prefill = {
        "product_name": clean_str(request.args.get("name"), 200),
        "barcode": clean_str(request.args.get("barcode"), 100),
        "manufacturer": clean_str(request.args.get("manufacturer"), 200),
        "composition": clean_str(request.args.get("composition"), 500),
        "min_stock_level": settings.default_min_stock or 10,
    }

    if request.method == "POST":
        try:
            product_name = clean_str(request.form.get("product_name"), 200)
            category = clean_str(request.form.get("category"), 100) or "Tablets"
            manufacturer = clean_str(request.form.get("manufacturer"), 200)
            composition = clean_str(request.form.get("composition"), 500)
            barcode = clean_str(request.form.get("barcode"), 100) or None
            pack_size = clean_str(request.form.get("pack_size"), 50)
            unit = clean_str(request.form.get("unit"), 30) or "Strips"
            min_stock = parse_positive_int(
                request.form.get("min_stock_level", settings.default_min_stock or 10),
                "Minimum Stock Level",
                allow_zero=True,
            )

            if not product_name:
                raise ValueError("Product Name is required.")

            dup_err = _check_duplicate_product(product_name, pack_size, barcode)
            if dup_err:
                raise ValueError(dup_err)

            image_filename = ""
            file = request.files.get("product_image")
            if file and file.filename:
                image_filename = save_uploaded_image(
                    file,
                    current_app.config["PRODUCT_UPLOAD_FOLDER"],
                    current_app.config["ALLOWED_IMAGE_EXTENSIONS"],
                )

            prod = Product(
                product_code=generate_code("PRD"),
                product_name=product_name,
                category=category,
                manufacturer=manufacturer,
                composition=composition,
                barcode=barcode,
                pack_size=pack_size,
                unit=unit,
                image_filename=image_filename,
                min_stock_level=min_stock,
                stock_on_order=0,
                status="Active",
            )
            db.session.add(prod)
            db.session.commit()
            try:
                generate_product_barcode_image(prod, current_app.config["BARCODE_IMAGES_FOLDER"])
            except Exception:
                pass
            flash(f"Product '{product_name}' ({prod.product_code}) registered successfully!", "success")
            return redirect(url_for("products.detail_product", product_id=prod.id))
        except ValueError as err:
            flash(str(err), "danger")
            prefill = request.form.to_dict()

    return render_template(
        "products/add_manual.html",
        categories=MEDICINE_CATEGORIES,
        units=MEDICINE_UNITS,
        prefill=prefill,
    )


@products_bp.route("/<int:product_id>")
@login_required
def detail_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products"))

    settings = get_settings()
    near_days = int(settings.near_expiry_days or 30)
    today = today_date()
    suppliers = {s.id: s.supplier_name for s in Supplier.query.all()}

    batches = Batch.query.filter_by(product_id=product_id).order_by(Batch.expiry_date.asc()).all()
    usable_stock = 0
    for b in batches:
        b.supplier_name = suppliers.get(b.supplier_id, "-")
        b.expiry_info = classify_batch_expiry(b, near_days, today)
        if b.status == "Active" and int(b.available_qty) > 0 and b.expiry_date and b.expiry_date >= today:
            usable_stock += int(b.available_qty)

    movements = (
        StockMovement.query.filter_by(product_id=product_id)
        .order_by(StockMovement.created_at.desc())
        .limit(15)
        .all()
    )
    return render_template(
        "products/detail.html",
        product=product,
        batches=batches,
        usable_stock=usable_stock,
        movements=movements,
    )


@products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products"))

    if request.method == "POST":
        try:
            product_name = clean_str(request.form.get("product_name"), 200)
            category = clean_str(request.form.get("category"), 100) or "Tablets"
            manufacturer = clean_str(request.form.get("manufacturer"), 200)
            composition = clean_str(request.form.get("composition"), 500)
            barcode = clean_str(request.form.get("barcode"), 100) or None
            pack_size = clean_str(request.form.get("pack_size"), 50)
            unit = clean_str(request.form.get("unit"), 30) or "Strips"
            status = clean_str(request.form.get("status"), 20) or "Active"
            if status not in {"Active", "Inactive"}:
                status = "Active"

            min_stock = parse_positive_int(
                request.form.get("min_stock_level", 10), "Minimum Stock Level", allow_zero=True
            )
            on_order = parse_positive_int(
                request.form.get("stock_on_order", 0), "Stock Already on Order", allow_zero=True
            )

            if not product_name:
                raise ValueError("Product Name is required.")

            dup_err = _check_duplicate_product(product_name, pack_size, barcode, exclude_id=product_id)
            if dup_err:
                raise ValueError(dup_err)

            product.product_name = product_name
            product.category = category
            product.manufacturer = manufacturer
            product.composition = composition
            product.barcode = barcode
            product.pack_size = pack_size
            product.unit = unit
            product.min_stock_level = min_stock
            product.stock_on_order = on_order
            product.status = status
            product.updated_at = utc_now()

            file = request.files.get("product_image")
            if file and file.filename:
                product.image_filename = save_uploaded_image(
                    file,
                    current_app.config["PRODUCT_UPLOAD_FOLDER"],
                    current_app.config["ALLOWED_IMAGE_EXTENSIONS"],
                )

            db.session.commit()
            try:
                generate_product_barcode_image(product, current_app.config["BARCODE_IMAGES_FOLDER"])
            except Exception:
                pass
            flash("Product details updated successfully.", "success")
            return redirect(url_for("products.detail_product", product_id=product_id))
        except ValueError as err:
            flash(str(err), "danger")

    return render_template(
        "products/edit.html",
        product=product,
        categories=MEDICINE_CATEGORIES,
        units=MEDICINE_UNITS,
    )


@products_bp.route("/<int:product_id>/delete", methods=["POST"])
@login_required
def delete_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products"))

    active_stock = Batch.query.filter(Batch.product_id == product_id, Batch.available_qty > 0).count()
    if active_stock > 0:
        flash(
            "Cannot delete product while batches still have available stock. Set status to Inactive or clear stock first.",
            "warning",
        )
        return redirect(url_for("products.detail_product", product_id=product_id))

    pname = product.product_name
    db.session.delete(product)
    db.session.commit()
    flash(f"Product '{pname}' deleted.", "info")
    return redirect(url_for("products.list_products"))


@products_bp.route("/barcode", methods=["GET", "POST"])
@login_required
def barcode_scanner():
    scanned_code = clean_str(request.values.get("barcode"), 100)
    matched_product = None
    usable_stock = 0
    scan_error = ""

    if request.method == "POST" and "barcode_image" in request.files:
        file = request.files.get("barcode_image")
        if file and file.filename:
            try:
                saved = save_uploaded_image(
                    file,
                    current_app.config["OCR_UPLOAD_FOLDER"],
                    current_app.config["ALLOWED_IMAGE_EXTENSIONS"],
                )
                img_path = os.path.join(current_app.config["OCR_UPLOAD_FOLDER"], saved)
                decoded, err = decode_barcode_from_image(img_path)
                if decoded:
                    scanned_code = decoded
                else:
                    scan_error = err
            except ValueError as err:
                scan_error = str(err)

    if scanned_code:
        matched_product = find_product_by_barcode(scanned_code)
        if matched_product:
            usable_stock = get_usable_stock_map().get(matched_product.id, 0)
        elif not scan_error:
            scan_error = (
                f"No product found in local MySQL database for barcode '{scanned_code}'. "
                "You can register it manually below."
            )

    return render_template(
        "products/barcode_scanner.html",
        scanned_code=scanned_code,
        matched_product=matched_product,
        usable_stock=usable_stock,
        scan_error=scan_error,
        categories=MEDICINE_CATEGORIES,
        units=MEDICINE_UNITS,
        mobile_bridge_url=f"{_get_lan_base_url()}{url_for('products.mobile_scanner', token=_get_bridge_token())}",
        mobile_seq=_MOBILE_SCAN_STATE["seq"],
    )


def _serialize_barcode_match(prod, extra: dict = None) -> dict:
    """Build rich JSON payload with product, latest batch prices, and next FEFO batch for auto-fill."""
    usable = get_usable_stock_map().get(prod.id, 0)
    latest = (
        Batch.query.filter_by(product_id=prod.id)
        .order_by(Batch.id.desc())
        .first()
    )
    fefo_list = get_fefo_batches(prod.id)
    fefo = fefo_list[0] if fefo_list else None

    payload = {
        "found": True,
        "id": prod.id,
        "product_code": prod.product_code,
        "product_name": prod.product_name,
        "category": prod.category,
        "manufacturer": prod.manufacturer,
        "composition": prod.composition,
        "barcode": prod.barcode,
        "pack_size": prod.pack_size,
        "unit": prod.unit,
        "min_stock_level": prod.min_stock_level,
        "usable_stock": usable,
        "latest_batch": (
            {
                "batch_number": latest.batch_number,
                "purchase_price": float(latest.purchase_price),
                "selling_price": float(latest.selling_price),
                "mrp": float(latest.mrp),
                "supplier_id": latest.supplier_id,
            }
            if latest
            else None
        ),
        "fefo_batch": (
            {
                "id": fefo.id,
                "batch_number": fefo.batch_number,
                "available_qty": int(fefo.available_qty),
                "selling_price": float(fefo.selling_price),
                "mrp": float(fefo.mrp),
                "expiry_date": format_date(fefo.expiry_date),
            }
            if fefo
            else None
        ),
        "detail_url": url_for("products.detail_product", product_id=prod.id),
        "add_batch_url": url_for("batches.add_batch", product_id=prod.id),
        "record_sale_url": url_for("sales.record", barcode=prod.barcode or ""),
        "stock_inward_url": url_for("stock.inward", barcode=prod.barcode or ""),
    }
    if extra:
        payload.update(extra)
    return payload


@products_bp.route("/api/barcode-lookup")
@login_required
def api_barcode_lookup():
    """JSON endpoint used by live webcam/mobile/USB barcode scanners for instant auto-fill."""
    code = clean_str(request.args.get("barcode"), 100)
    if not code:
        return jsonify({"found": False, "error": "Empty barcode"}), 400

    prod = find_product_by_barcode(code)
    if not prod:
        return jsonify(
            {
                "found": False,
                "barcode": code,
                "register_url": url_for("products.add_product", barcode=code),
            }
        )

    return jsonify(_serialize_barcode_match(prod))


@products_bp.route("/api/barcode-image", methods=["POST"])
@login_required
def api_barcode_image():
    """Fast in-memory barcode decode (zxing-cpp + OpenCV) + MySQL lookup for camera frames & uploads."""
    file = request.files.get("barcode_image")
    if not file or not file.filename:
        return jsonify({"decoded": False, "error": "No image file provided."}), 400

    from app.utils.validators import allowed_image_file
    if not allowed_image_file(file.filename, current_app.config["ALLOWED_IMAGE_EXTENSIONS"]):
        return jsonify({"decoded": False, "error": "Invalid image type. Allowed: PNG, JPG, JPEG, WEBP."}), 400

    raw_bytes = file.read()
    if not raw_bytes:
        return jsonify({"decoded": False, "error": "Uploaded image is empty."}), 400

    decoded_code, err = decode_barcode_from_bytes(raw_bytes)
    if not decoded_code:
        return jsonify({"decoded": False, "error": err})

    prod = find_product_by_barcode(decoded_code)
    if not prod:
        return jsonify(
            {
                "decoded": True,
                "barcode": decoded_code,
                "found": False,
                "register_url": url_for("products.add_product", barcode=decoded_code),
            }
        )

    return jsonify(_serialize_barcode_match(prod, {"decoded": True, "barcode": decoded_code}))


@products_bp.route("/api/quick-register", methods=["POST"])
@login_required
def api_quick_register():
    """Save a newly scanned product directly from the Barcode Scanner page."""
    try:
        product_name = clean_str(request.form.get("product_name"), 200)
        category = clean_str(request.form.get("category"), 100) or "Tablets"
        manufacturer = clean_str(request.form.get("manufacturer"), 200)
        composition = clean_str(request.form.get("composition"), 500)
        barcode = clean_str(request.form.get("barcode"), 100) or None
        pack_size = clean_str(request.form.get("pack_size"), 50)
        unit = clean_str(request.form.get("unit"), 30) or "Strips"
        min_stock = parse_positive_int(
            request.form.get("min_stock_level", 10),
            "Minimum Stock Level",
            allow_zero=True,
        )

        if not product_name:
            raise ValueError("Product Name is required.")

        dup_err = _check_duplicate_product(product_name, pack_size, barcode)
        if dup_err:
            raise ValueError(dup_err)

        prod = Product(
            product_code=generate_code("PRD"),
            product_name=product_name,
            category=category,
            manufacturer=manufacturer,
            composition=composition,
            barcode=barcode,
            pack_size=pack_size,
            unit=unit,
            image_filename="",
            min_stock_level=min_stock,
            stock_on_order=0,
            status="Active",
        )
        db.session.add(prod)
        db.session.commit()
        try:
            generate_product_barcode_image(prod, current_app.config["BARCODE_IMAGES_FOLDER"])
        except Exception:
            pass
        return jsonify(_serialize_barcode_match(prod, {"saved": True, "message": "Product registered successfully!"}))
    except ValueError as err:
        return jsonify({"saved": False, "error": str(err)}), 400


@products_bp.route("/mobile-scanner")
def mobile_scanner():
    """Mobile-optimized camera scanner page (opens from phone QR/URL on same Wi-Fi)."""
    if not _is_valid_bridge_request():
        return redirect(url_for("auth.login", next=request.url))
    return render_template(
        "products/mobile_scanner.html",
        token=_get_bridge_token(),
    )


@products_bp.route("/api/mobile-scan-push", methods=["POST"])
def api_mobile_scan_push():
    """Receive photo or barcode from phone camera, decode with ZXing/OpenCV, and notify PC."""
    if not _is_valid_bridge_request():
        return jsonify({"decoded": False, "error": "Unauthorized mobile bridge token."}), 401

    decoded_code = clean_str(request.form.get("barcode"), 100)
    if not decoded_code:
        file = request.files.get("barcode_image")
        if not file or not file.filename:
            return jsonify({"decoded": False, "error": "Please capture a barcode photo."}), 400
        raw_bytes = file.read()
        decoded_code, err = decode_barcode_from_bytes(raw_bytes)
        if not decoded_code:
            return jsonify({"decoded": False, "error": err})

    with _MOBILE_SCAN_LOCK:
        _MOBILE_SCAN_STATE["seq"] += 1
        _MOBILE_SCAN_STATE["barcode"] = decoded_code
        seq = _MOBILE_SCAN_STATE["seq"]

    prod = find_product_by_barcode(decoded_code)
    if not prod:
        return jsonify(
            {
                "decoded": True,
                "seq": seq,
                "barcode": decoded_code,
                "found": False,
                "message": "Sent to PC! Not yet in catalog (Quick-Save opened on PC).",
            }
        )
    return jsonify(_serialize_barcode_match(prod, {"decoded": True, "seq": seq, "barcode": decoded_code}))


@products_bp.route("/api/mobile-scan-poll")
@login_required
def api_mobile_scan_poll():
    """Polled by PC browser to receive barcodes scanned on the paired mobile phone."""
    try:
        since = int(request.args.get("since", 0))
    except ValueError:
        since = 0

    with _MOBILE_SCAN_LOCK:
        cur_seq = _MOBILE_SCAN_STATE["seq"]
        cur_code = _MOBILE_SCAN_STATE["barcode"]

    if cur_seq <= since or not cur_code:
        return jsonify({"has_new": False, "seq": cur_seq})

    prod = find_product_by_barcode(cur_code)
    if not prod:
        return jsonify(
            {
                "has_new": True,
                "seq": cur_seq,
                "barcode": cur_code,
                "found": False,
                "register_url": url_for("products.add_product", barcode=cur_code),
            }
        )
    return jsonify(_serialize_barcode_match(prod, {"has_new": True, "seq": cur_seq, "barcode": cur_code}))


@products_bp.route("/api/mobile-qr.png")
@login_required
def api_mobile_qr_png():
    """Generate a QR code PNG pointing to the Mobile Camera Scanner page on LAN."""
    import numpy as np
    import zxingcpp
    from PIL import Image, ImageOps

    bridge_url = f"{_get_lan_base_url()}{url_for('products.mobile_scanner', token=_get_bridge_token())}"
    qr = zxingcpp.create_barcode(bridge_url, zxingcpp.BarcodeFormat.QRCode)
    img = ImageOps.expand(Image.fromarray(np.asarray(qr.to_image(scale=6))), border=16, fill="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), mimetype="image/png")


@products_bp.route("/<int:product_id>/barcode-image")
@login_required
def download_product_barcode(product_id):
    """Generate (if needed) and serve the product's scannable PNG barcode card."""
    prod = db.session.get(Product, product_id)
    if not prod:
        flash("Product not found.", "warning")
        return redirect(url_for("products.list_products"))
    path = generate_product_barcode_image(prod, current_app.config["BARCODE_IMAGES_FOLDER"])
    return send_file(path, mimetype="image/png", as_attachment=False, download_name=os.path.basename(path))


@products_bp.route("/ocr", methods=["GET", "POST"])
@login_required
def ocr_scanner():
    settings = get_settings()
    ocr_result = None
    suppliers = Supplier.query.order_by(Supplier.supplier_name.asc()).all()

    if request.method == "POST":
        action = request.form.get("action", "extract")

        if action == "extract":
            file = request.files.get("package_image")
            if not file or not file.filename:
                flash("Please upload or capture a medicine packaging image first.", "warning")
            else:
                try:
                    saved = save_uploaded_image(
                        file,
                        current_app.config["OCR_UPLOAD_FOLDER"],
                        current_app.config["ALLOWED_IMAGE_EXTENSIONS"],
                    )
                    img_path = os.path.join(current_app.config["OCR_UPLOAD_FOLDER"], saved)
                    ocr_result = extract_medicine_details(
                        img_path, current_app.config.get("TESSERACT_CMD", "")
                    )
                    if not ocr_result["success"]:
                        flash(ocr_result["error"], "warning")
                    else:
                        flash("Text extracted! Review and confirm every field before saving.", "info")
                except ValueError as err:
                    flash(str(err), "danger")

        elif action == "confirm_save":
            try:
                product_name = clean_str(request.form.get("product_name"), 200)
                category = clean_str(request.form.get("category"), 100) or "Tablets"
                manufacturer = clean_str(request.form.get("manufacturer"), 200)
                composition = clean_str(request.form.get("composition"), 500)
                barcode = clean_str(request.form.get("barcode"), 100) or None
                pack_size = clean_str(request.form.get("pack_size"), 50)
                unit = clean_str(request.form.get("unit"), 30) or "Strips"
                min_stock = parse_positive_int(
                    request.form.get("min_stock_level", settings.default_min_stock or 10),
                    "Minimum Stock Level",
                    allow_zero=True,
                )

                if not product_name:
                    raise ValueError("Product Name is required before saving.")

                dup_err = _check_duplicate_product(product_name, pack_size, barcode)
                if dup_err:
                    raise ValueError(dup_err)

                prod = Product(
                    product_code=generate_code("PRD"),
                    product_name=product_name,
                    category=category,
                    manufacturer=manufacturer,
                    composition=composition,
                    barcode=barcode,
                    pack_size=pack_size,
                    unit=unit,
                    image_filename="",
                    min_stock_level=min_stock,
                    stock_on_order=0,
                    status="Active",
                )
                db.session.add(prod)
                db.session.commit()
                try:
                    generate_product_barcode_image(prod, current_app.config["BARCODE_IMAGES_FOLDER"])
                except Exception:
                    pass

                batch_no = clean_str(request.form.get("batch_number"), 50)
                exp_str = clean_str(request.form.get("expiry_date"), 20)
                qty_str = clean_str(request.form.get("initial_qty"), 20)
                if batch_no and exp_str and qty_str:
                    qty = parse_positive_int(qty_str, "Initial Batch Quantity")
                    mrp = parse_non_negative_float(request.form.get("mrp", 0) or 0, "MRP")
                    purchase_price = parse_non_negative_float(
                        request.form.get("purchase_price", mrp) or mrp, "Purchase Price"
                    )
                    selling_price = parse_non_negative_float(
                        request.form.get("selling_price", mrp) or mrp, "Selling Price"
                    )
                    mfg_dt = parse_date_value(
                        request.form.get("mfg_date"), "Manufacturing Date", required=False
                    )
                    exp_dt = parse_date_value(exp_str, "Expiry Date", required=True)
                    sup_id = to_int_id(request.form.get("supplier_id"))
                    record_stock_inward(
                        product_id=prod.id,
                        batch_number=batch_no,
                        supplier_id=sup_id,
                        quantity=qty,
                        purchase_price=purchase_price,
                        mrp=mrp,
                        selling_price=selling_price,
                        mfg_date=mfg_dt,
                        expiry_date=exp_dt,
                        purchase_date=today_date(),
                        notes="Created via OCR Product Registration",
                    )

                flash(f"Product '{product_name}' confirmed and saved!", "success")
                return redirect(url_for("products.detail_product", product_id=prod.id))
            except ValueError as err:
                db.session.rollback()
                flash(str(err), "danger")
                ocr_result = {
                    "success": True,
                    "raw_text": request.form.get("raw_text", ""),
                    "extracted": {
                        "product_name": request.form.get("product_name", ""),
                        "manufacturer": request.form.get("manufacturer", ""),
                        "composition": request.form.get("composition", ""),
                        "batch_number": request.form.get("batch_number", ""),
                        "mfg_date": request.form.get("mfg_date", ""),
                        "expiry_date": request.form.get("expiry_date", ""),
                        "mrp": request.form.get("mrp", ""),
                    },
                    "error": None,
                }

    return render_template(
        "products/ocr_scanner.html",
        ocr_result=ocr_result,
        categories=MEDICINE_CATEGORIES,
        units=MEDICINE_UNITS,
        suppliers=suppliers,
        default_min_stock=settings.default_min_stock or 10,
    )

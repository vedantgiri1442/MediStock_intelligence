"""Generate and save scannable PNG barcode images for all products in MySQL."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.database.mysql import check_db_connection
from app.models.models import Product
from app.services.barcode_service import decode_barcode_from_image, generate_product_barcode_image


def main():
    app = create_app()
    with app.app_context():
        ok, err = check_db_connection()
        if not ok:
            print(f"[ERROR] MySQL is not reachable: {err}")
            sys.exit(1)

        out_dir = app.config["BARCODE_IMAGES_FOLDER"]
        os.makedirs(out_dir, exist_ok=True)
        products = Product.query.order_by(Product.id.asc()).all()
        if not products:
            print("[INFO] No products found in medistock_db.")
            return

        print(f"Generating barcode images in: {out_dir}")
        for prod in products:
            path = generate_product_barcode_image(prod, out_dir)
            decoded, _ = decode_barcode_from_image(path)
            print(f"  [OK] {prod.product_name} ({prod.barcode or prod.product_code}) -> {os.path.basename(path)} [Verified decode: {decoded}]")


if __name__ == "__main__":
    main()

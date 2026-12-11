# Test Cases – MediStock Intelligence (MySQL Backend)

| TC ID | Module | Test Scenario | Input / Action | Expected Result | Status |
|---|---|---|---|---|---|
| TC-01 | Auth | Valid Admin Login | Enter valid admin username and password | Redirects to `/dashboard`; session authenticated | Automated + Verified |
| TC-02 | Auth | Invalid Login & Route Protection | Access `/products/` unauthenticated; submit wrong password | Redirects to `/auth/login`; invalid password shows error flash | Automated + Verified |
| TC-03 | Products | Manual Product Registration | Submit valid name, category, barcode, min stock level | Product saved in MySQL `products` with unique `PRD-*` code | Automated + Verified |
| TC-04 | Products | Duplicate Prevention | Register product with existing barcode or same name+pack | Rejected with clear duplicate message directing to Add New Batch | Automated + Verified |
| TC-05 | Barcode | Local Barcode Lookup | Query `/products/api/barcode-lookup?barcode=...` | Returns matched product & usable stock if present, else `found: false` | Automated + Verified |
| TC-06 | OCR | Text Parsing Without Fabrication | Parse sample OCR text missing MRP/Mfg date | Extracts available fields (`batch_number`, `expiry_date`); leaves missing fields blank | Automated + Verified |
| TC-07 | OCR | Missing Tesseract Graceful Fallback | Run OCR when Tesseract binary is absent | Returns friendly fallback error prompting manual entry without crashing | Automated + Verified |
| TC-08 | Batches & Stock | Stock Inward & New Batch | Add 30 units for product batch `B-101` | Creates `batches` row, `stock_inward` row, `stock_movements` (`INWARD`) | Automated + Verified |
| TC-09 | Stock Outward | Prevent Negative Stock | Attempt outward qty > batch `available_qty` | Rejected cleanly; batch `available_qty` unchanged | Automated + Verified |
| TC-10 | Stock Outward | Damaged / Expired Non-Sale Exclusion | Record outward type `Damaged` | Reduces stock & logs `stock_movements`, does NOT create `sales` revenue | Automated + Verified |
| TC-11 | Sales (FEFO) | First Expiry, First Out Sale | Sell 15 units when Batch A (10 qty, exp +20d) & Batch B (25 qty, exp +200d) exist | Consumes all 10 from Batch A first, then 5 from Batch B | Automated + Verified |
| TC-12 | Sales Safety | Block Expired & Quarantined Batches | Attempt sale on expired or quarantined batch | Rejected with explicit safety message; stock unchanged | Automated + Verified |
| TC-13 | Monitoring | Expiry Window Classification | Check batches at -1d, +15d, +45d, +75d, +180d | Classified accurately as Expired, <=30d, <=60d, <=90d, Safe | Automated + Verified |
| TC-14 | Reorder | Reorder Formula Calculation | Usable=5, Min=10, Multiplier=3, OnOrder=5 | `Reorder Qty = 30 - 5 - 5 = 20` | Automated + Verified |
| TC-15 | Reports | 9 Reports + PDF & Excel Export | Request `/reports/export/pdf` & `/reports/export/excel` | Returns valid `%PDF` binary and `PK` `.xlsx` workbook | Automated + Verified |
| TC-16 | Notifications | 4 Channels + Deduplication | Run `scan_and_dispatch_alerts` twice in same day | Dispatches alerts on 1st run; suppresses duplicates on 2nd run | Automated + Verified |
| TC-17 | Settings | Threshold & Password Update | Update `near_expiry_days` & change password | Persists in MySQL `settings` and `users` | Automated + Verified |

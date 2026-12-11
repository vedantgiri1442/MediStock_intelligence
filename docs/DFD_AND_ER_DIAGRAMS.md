# Data Flow Diagrams (DFD) & Relational ER Design (MySQL)

## 1. Level 0 DFD (Context Diagram)

```mermaid
flowchart LR
    Admin["Admin / Pharmacy Owner"]
    Gateways["External Notification Gateways\n(SMTP Email, WhatsApp Cloud API, SMS API)"]
    Camera["Webcam / Packaging Image"]
    System(("MediStock Intelligence\nWeb Application"))
    DB[("MySQL 8.0\nmedistock_db")]

    Admin -- "Login, Products, Batches, Inward/Outward, Sales, Filters, Settings" --> System
    Camera -- "Barcode Scan / Packaging Photo" --> System
    System -- "Dashboard, Charts, Alerts, PDF/Excel Reports" --> Admin
    System <-- "SQL Queries across 10 Tables" --> DB
    System -- "Low Stock, Expiry & Reorder Alerts" --> Gateways
```

---

## 2. Level 1 DFD (Core Modules)

```mermaid
flowchart TD
    Admin["Admin / Pharmacy Owner"] --> P1["1.0 Auth & Settings"]
    Admin --> P2["2.0 Smart Product Registration\n(Manual / Barcode / OCR)"]
    Admin --> P3["3.0 Batch & Stock Management\n(Inward / Outward / Adjustment)"]
    Admin --> P4["4.0 Sales Management\n(FEFO Allocation)"]
    Admin --> P5["5.0 Monitoring & Reorder\n(Expiry 30/60/90 & Low Stock)"]
    Admin --> P6["6.0 Reports & Notifications\n(PDF / Excel / 4 Channels)"]

    P1 <--> D1[("users, settings")]
    P2 <--> D2[("products")]
    P3 <--> D3[("batches, suppliers, stock_inward,\nstock_outward, stock_movements")]
    P4 <--> D3
    P4 --> D4[("sales")]
    D2 --> P5
    D3 --> P5
    P5 --> P6
    D4 --> P6
    P6 --> D5[("notifications")]
```

---

## 3. Level 2 DFD (FEFO Sale & Expiry Prevention Flow)

```mermaid
flowchart LR
    Req["Sale Request (Product, Qty, Date)"] --> CheckBatch{"SELECT Active Non-Expired\nBatches ORDER BY\nexpiry_date ASC"}
    CheckBatch -- "Usable Qty < Requested" --> Block["Reject Sale:\nInsufficient Usable Stock"]
    CheckBatch -- "Usable Qty >= Requested" --> Deduct["Atomic UPDATE batches\nSET available_qty = available_qty - qty"]
    Deduct --> LogSale["INSERT INTO sales"]
    Deduct --> LogOut["INSERT INTO stock_outward (Sold)"]
    Deduct --> LogMov["INSERT INTO stock_movements (SALE)"]
```

---

## 4. Relational Entity-Relationship Diagram (MySQL `medistock_db`)

```mermaid
erDiagram
    USERS {
        int id PK
        varchar username UK
        varchar email UK
        varchar password_hash
        varchar full_name
        varchar role
        datetime created_at
    }
    PRODUCTS {
        int id PK
        varchar product_code UK
        varchar product_name
        varchar category
        varchar manufacturer
        text composition
        varchar barcode UK
        varchar pack_size
        varchar unit
        int min_stock_level
        int desired_stock
        int stock_on_order
        varchar status
        datetime created_at
    }
    SUPPLIERS {
        int id PK
        varchar supplier_name
        varchar contact_person
        varchar phone
        varchar email
        text address
    }
    BATCHES {
        int id PK
        varchar batch_number
        int product_id FK
        int supplier_id FK
        int purchase_qty
        int available_qty
        float purchase_price
        float selling_price
        float mrp
        date mfg_date
        date expiry_date
        varchar status
    }
    STOCK_INWARD {
        int id PK
        varchar invoice_no
        int product_id FK
        int batch_id FK
        int supplier_id FK
        int quantity
        float purchase_price
        float total_cost
        date purchase_date
    }
    STOCK_OUTWARD {
        int id PK
        int product_id FK
        int batch_id FK
        varchar outward_type
        int quantity
        float unit_price
        date outward_date
        text reason
    }
    SALES {
        int id PK
        varchar sale_code UK
        int product_id FK
        int batch_id FK
        int outward_id FK
        int quantity_sold
        float selling_price
        float total_amount
        date sale_date
        varchar customer_name
    }
    STOCK_MOVEMENTS {
        int id PK
        varchar transaction_code
        int product_id FK
        int batch_id FK
        varchar movement_type
        int quantity
        int reference_id
        date transaction_date
    }
    NOTIFICATIONS {
        int id PK
        varchar alert_type
        varchar channel
        varchar title
        text message
        int product_id FK
        int batch_id FK
        varchar dedup_key
        varchar status
        boolean is_read
        datetime created_at
    }
    SETTINGS {
        int id PK
        varchar key UK
        varchar pharmacy_name
        int default_min_stock
        int near_expiry_days
        int desired_stock_multiplier
        boolean enable_cmd
        boolean enable_email
        boolean enable_whatsapp
        boolean enable_sms
        boolean test_mode
    }

    PRODUCTS ||--o{ BATCHES : "has batches"
    SUPPLIERS ||--o{ BATCHES : "supplies"
    PRODUCTS ||--o{ STOCK_INWARD : "receives"
    BATCHES ||--o{ STOCK_INWARD : "updated by"
    PRODUCTS ||--o{ STOCK_OUTWARD : "exits"
    BATCHES ||--o{ STOCK_OUTWARD : "deducted by"
    PRODUCTS ||--o{ SALES : "sold in"
    BATCHES ||--o{ SALES : "allocated FEFO"
    PRODUCTS ||--o{ STOCK_MOVEMENTS : "audited in"
    BATCHES ||--o{ STOCK_MOVEMENTS : "tracked in"
    PRODUCTS ||--o{ NOTIFICATIONS : "triggers"
    BATCHES ||--o{ NOTIFICATIONS : "triggers"
```

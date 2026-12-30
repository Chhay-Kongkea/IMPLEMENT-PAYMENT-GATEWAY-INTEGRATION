# Payment Gateway Integration Service (FastAPI + Bakong KHQR + Stripe)

Production-structured FastAPI Payment Service implementing **Part 1 (Bakong KHQR & Open API)** and **Part 2 (Stripe Checkout UI Modes, Webhooks & Custom Payment Page)**.

## Project Structure

```text
├── app/
│   ├── main.py                  # FastAPI app factory, lifespan, CORS, error handlers
│   ├── core/
│   │   ├── config.py            # Pydantic BaseSettings (.env loading & validation)
│   │   ├── database.py          # Async SQLAlchemy engine, session factory, Base
│   │   ├── exceptions.py        # Domain exceptions & consistent JSON handlers
│   │   └── logging.py           # Structured logging
│   ├── models/
│   │   └── payment.py           # SQLAlchemy Payment model & enums
│   ├── schemas/
│   │   ├── common.py            # Health & error schemas
│   │   ├── bakong.py            # KHQR & all 10 Bakong API schemas
│   │   ├── stripe.py            # Public Stripe config & webhook response schemas
│   │   └── payment.py           # Section C Payment Service schemas
│   ├── clients/
│   │   ├── khqr.py              # Pure-Python KHQR (TLV, CRC-16/CCITT-FALSE, MD5)
│   │   ├── bakong_client.py     # Async httpx client for all 10 Bakong APIs + 401 auto-renew
│   │   └── stripe_client.py     # Stripe client (embedded_page, form, elements + webhooks)
│   ├── services/
│   │   └── payment_service.py   # Orchestration, double-pay guard, verification, batch check
│   ├── routers/
│   │   ├── health.py            # GET /health
│   │   ├── payments.py          # Section C endpoints + helper routes
│   │   └── bakong.py            # All 10 Bakong API routes + KHQR preview + quota
│   └── utils/
│       └── qr_image.py          # qrcode[pil] PNG renderer
├── frontend/                    # React + Vite + TypeScript custom checkout page
├── tests/                       # Automated unit & API integration tests
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## Setup

### 1. Environment Variables

```bash
cp .env.example .env
```

Fill in your real `BAKONG_API_TOKEN`, `BAKONG_REGISTERED_EMAIL`, `BAKONG_ACCOUNT_ID`, `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, and `STRIPE_WEBHOOK_SECRET`. Never commit `.env`.

### 2. Run Backend with Docker Compose

```bash
docker compose up --build
```

API docs will be available at `http://localhost:8000/docs`.

### 3. Run Backend Locally (uv)

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

### 4. Run Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 5. Stripe Webhook Testing (Stripe CLI)

```bash
stripe listen --forward-to http://localhost:8000/api/payments/webhooks/stripe
```

Copy the printed `whsec_...` secret into `STRIPE_WEBHOOK_SECRET`.

### 6. Run Tests

```bash
uv run pytest -v
```

## Part 1: Bakong KHQR & 10 Open APIs

- **Pure-Python KHQR (`app/clients/khqr.py`)**: Implements EMVCo TLV encoding/parsing, CRC-16/CCITT-FALSE (`poly=0x1021`, `init=0xFFFF`), MD5 hashing, and dynamic expiry (Tag `99`).
- **All 10 Bakong POST APIs (`app/clients/bakong_client.py`)**:
  1. `POST /api/bakong/renew_token` → `/v1/renew_token`
  2. `POST /api/bakong/generate_deeplink_by_qr` → `/v1/generate_deeplink_by_qr`
  3. `POST /api/bakong/check_transaction_by_md5` → `/v1/check_transaction_by_md5`
  4. `POST /api/bakong/check_transaction_by_hash` → `/v1/check_transaction_by_hash`
  5. `POST /api/bakong/check_transaction_by_short_hash` → `/v1/check_transaction_by_short_hash`
  6. `POST /api/bakong/check_bakong_account` → `/v1/check_bakong_account`
  7. `POST /api/bakong/check_transaction_by_instruction_ref` → `/v1/check_transaction_by_instruction_ref`
  8. `POST /api/bakong/check_transaction_by_external_ref` → `/v1/check_transaction_by_external_ref`
  9. `POST /api/bakong/check_transaction_by_md5_list` → `/v1/check_transaction_by_md5_list` (max 50)
  10. `POST /api/bakong/check_transaction_by_hash_list` → `/v1/check_transaction_by_hash_list` (max 50)
- **401 Token Auto-Renewal**: Automatically calls `/v1/renew_token` on HTTP 401 and retries the original request once.
- **Rate-Limit Protection**: Tracks daily outbound calls against Bakong's `100 requests/day` limit and provides cooldown + batch MD5 checking (`POST /api/payments/bakong/check-batch`).
- **Strict Verification**: Before marking a Bakong payment `PAID`, `verify_bakong_transaction_match()` verifies receiver account (`toAccountId`), `currency`, and exact `amount`.

## Part 2: Stripe UI Modes Comparison (`2026-03-25.dahlia`)

| `ui_mode` | Who Hosts the Page | Customization Level | React Component | When to Use |
| :--- | :--- | :--- | :--- | :--- |
| **`hosted_page`** | Stripe (redirect to `session.url`) | **Low** — Stripe branding/logo & colors only | None (redirect) | Fastest integration, minimal frontend work, standalone checkout |
| **`embedded_page`** | Stripe iframe inside your website | **Medium-Low** — fits inside your layout container | `EmbeddedCheckout` | Want Stripe's full Checkout UX without leaving your domain |
| **`form`** | Your page wraps Stripe's checkout form | **Medium** — you control surrounding order summary & layout | `EmbeddedCheckout` / `CheckoutForm` | Want a side-by-side order summary with Stripe-managed form fields |
| **`elements`** | Fully hosted on your own payment page | **High** — full styling via Appearance API, custom tabs & mixed payment methods | `PaymentElement` | Final custom checkout combining Bakong KHQR + Stripe seamlessly |

## Example API Requests

### Create a Bakong KHQR Payment

```bash
curl -X POST http://localhost:8000/api/payments \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-2026-0001",
    "amount": 1.00,
    "currency": "USD",
    "method": "BAKONG",
    "bill_number": "BILL-0001",
    "expiry_seconds": 300
  }'
```

### Fetch KHQR PNG Image

```bash
curl http://localhost:8000/api/payments/<payment_id>/qr --output khqr.png
```

### Create a Stripe Checkout Payment (`elements`, `embedded_page`, or `form`)

```bash
curl -X POST http://localhost:8000/api/payments \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-2026-0002",
    "amount": 12.50,
    "currency": "USD",
    "method": "STRIPE",
    "ui_mode": "elements",
    "customer_email": "customer@example.com"
  }'
```

### Batch Check Pending Bakong Payments (up to 50 in 1 API call)

```bash
curl -X POST http://localhost:8000/api/payments/bakong/check-batch \
  -H "Content-Type: application/json" \
  -d '{}'
```

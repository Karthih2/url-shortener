<img src="https://img.shields.io/badge/littlelink-URL%20Shortener%20%26%20Analytics-2e775e?style=for-the-badge&logo=fastapi&logoColor=white" width="100%">

<h1 align="center">🔗 littlelink — URL Shortener</h1>
<p align="center"><b>FastAPI • PostgreSQL • React + Vite • Security-First Design</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-235e4a?logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/FastAPI-0.162-2e775e?logo=fastapi&logoColor=white">
  <img src="https://img.shields.io/badge/PostgreSQL-SQLAlchemy-1e2d29?logo=postgresql&logoColor=white">
  <img src="https://img.shields.io/badge/React-19-2e775e?logo=react&logoColor=white">
  <img src="https://img.shields.io/badge/Vite-8-235e4a?logo=vite&logoColor=white">
  <img src="https://img.shields.io/badge/Tests-52%20Passed-2e775e">
</p>

---

## 📌 Executive Summary

**littlelink** is a full-stack URL shortener built with **FastAPI**, **SQLAlchemy / PostgreSQL**, and **React + Vite**. It turns long web addresses into compact Base62 links or custom aliases, tracks real-time click analytics, supports link expiration, and isolates link management per creator using cryptographic owner tokens.

The backend is structured cleanly into routing, service, schema, and security layers, with SSRF/private-IP filtering, per-IP sliding-window rate limiting, strict security headers, and 52 automated `pytest` tests.

---

## 🧭 About the Project

Many toy URL shorteners skip input validation, rate limiting, and access control—leaving them open to redirect loops, SSRF, or unauthorized link deletion.

**littlelink** solves this without requiring user sign-up: each browser generates a cryptographically random `X-Owner-Token` stored locally and hashed on the server with HMAC-SHA256 (`OWNER_TOKEN_SECRET`). Only the link's creator (or an admin with `X-API-Key` / Bearer auth) can inspect analytics or delete a link, while public `/{short_code}` redirects stay fast and frictionless.

---

## ✅ Architecture & Implementation

### 1. Database Schema (`app/models.py`)
Two relational tables managed via SQLAlchemy ORM with `ON DELETE CASCADE` integrity:

| Table | Key Columns |
|---|---|
| `urls` | `id` (PK), `original_url`, `short_url` (unique), `custom_url` (unique), `created_at`, `expiration_date`, `owner_token_hash` |
| `analytics` | `id` (PK), `short_url` (FK → `urls.short_url`, unique), `click_count`, `last_accessed`, `geo_location` |

### 2. Short Code Generation & Deduplication (`app/utils.py`, `app/services.py`)
- **Salted Base62 encoding**: Generates 10-character codes (`62^10` space) from `SHA-256(url:attempt:salt)` with up to 5 collision-retry attempts.
- **Custom aliases**: Optional `custom_url` (3–10 alphanumeric/`_`/`-` characters), checked against existing codes and reserved paths.
- **Active-link deduplication**: Re-shortening the same URL as the same owner reuses the existing active link while automatically skipping expired links.

### 3. Security & Request Validation (`app/security.py`, `app/schemas.py`, `app/main.py`)
- **Target URL safety**: Blocks non-`http`/`https` schemes, `localhost`/`.local`/`.internal` hostnames, private/loopback/link-local/reserved IP addresses, and self-referential `APP_HOST` URLs.
- **Reserved slug protection**: Rejects reserved paths (`api`, `health`, `docs`, `redoc`, `openapi`, `admin`, `static`, `assets`).
- **Authentication & isolation**: Constant-time `secrets.compare_digest` checks for `ADMIN_API_KEY` and HMAC-SHA256 hashed `X-Owner-Token` ownership.
- **Bounded rate limiting**: Thread-safe, per-IP sliding-window rate limiter (`SlidingWindowRateLimiter`, max 10,000 buckets) with configurable `TRUST_PROXY_HEADERS`.
- **Hardened HTTP headers**: Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, strict API `Content-Security-Policy`, and production `Strict-Transport-Security`.

### 4. REST API Endpoints (`app/routes.py`)

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET` | `/api` | Public | API status message |
| `GET` | `/health` | Public | Health check |
| `POST` | `/api/shorten` | Public (30/min) | Create a short URL or custom alias |
| `GET` | `/api/urls` | Admin only | Paginated list of all URLs + click counts |
| `GET` | `/api/urls/{short_code}` | Owner or Admin | Retrieve URL metadata |
| `GET` | `/api/urls/{short_code}/analytics` | Owner or Admin | Retrieve click count and last accessed time |
| `DELETE` | `/api/urls/{short_code}` | Owner or Admin | Delete a URL and its analytics |
| `GET` | `/{short_code}` | Public (120/min) | Increment clicks and `302` redirect (`410` if expired) |

### 5. Frontend Workspace (`frontend/src/`)
- Built with **React 19** and **Vite 8**, styled in a clean sage-green palette (`#2e775e`, `#235e4a`, `#f7f8f5`) over an interactive `FaultyTerminal` WebGL background.
- Persists the user's `X-Owner-Token` and created short codes in `localStorage`, providing instant link creation, workspace summary stats, per-link analytics detail view, clipboard copy, and deletion.

---

## 📊 Verification & Tests

| Check | Scope | Result |
|---|---|---|
| `pytest -v` (`tests/test_api.py`) | API flows, SSRF/IP blocking, owner isolation, rate limiting, expiration, collisions | ✅ 52 / 52 Passed |
| `npm run lint` (`frontend/`) | ESLint across React components | ✅ Passed |
| `npm run build` (`frontend/`) | Production Vite bundle | ✅ Passed |

---

## 🧠 Design Decisions

- **Token-based ownership vs. accounts**: Using a client-generated `X-Owner-Token` hashed on the server gives users private link management and deletion without login friction.
- **Salted hashing over deterministic hashes**: Adding a random per-attempt salt prevents predictable short-code enumeration while keeping collision retries simple.
- **Explicit proxy trust**: `TRUST_PROXY_HEADERS` defaults to `false` so spoofed `X-Forwarded-For` headers cannot bypass rate limits unless deployed behind a trusted reverse proxy.

---

## 🚀 Run Locally

### Backend
```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env   # Fill in DB_URL, ADMIN_API_KEY, OWNER_TOKEN_SECRET
uvicorn app.main:app --reload
```

Run tests:
```bash
pytest -v
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## 🛠️ Tech Stack

<p align="left">
  <img src="https://img.shields.io/badge/Python-235e4a?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/FastAPI-2e775e?style=flat-square&logo=fastapi&logoColor=white">
  <img src="https://img.shields.io/badge/SQLAlchemy-1e2d29?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/PostgreSQL-235e4a?style=flat-square&logo=postgresql&logoColor=white">
  <img src="https://img.shields.io/badge/React-2e775e?style=flat-square&logo=react&logoColor=white">
  <img src="https://img.shields.io/badge/Vite-66736e?style=flat-square&logo=vite&logoColor=white">
  <img src="https://img.shields.io/badge/pytest-235e4a?style=flat-square&logo=pytest&logoColor=white">
</p>

---

<div align="center">

<h4>Built with FastAPI, PostgreSQL & React · ⭐ Star this repo if you found it useful</h4>

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:235e4a,100:2e775e&height=120&section=footer&animation=twinkling" width="100%"/>

</div>

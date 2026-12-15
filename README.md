<img src="https://img.shields.io/badge/littlelink-URL%20Shortener-2e775e?style=for-the-badge&logo=fastapi&logoColor=white" width="100%">

<h1 align="center">🔗 littlelink</h1>
<p align="center"><b>FastAPI • PostgreSQL • React + Vite</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-235e4a?logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/FastAPI-0.162-2e775e?logo=fastapi&logoColor=white">
  <img src="https://img.shields.io/badge/PostgreSQL-SQLAlchemy-1e2d29?logo=postgresql&logoColor=white">
  <img src="https://img.shields.io/badge/React-19-2e775e?logo=react&logoColor=white">
  <img src="https://img.shields.io/badge/Tests-52%20Passed-2e775e">
</p>

---

## 📌 What It Is

**littlelink** is a full-stack URL shortener with real-time click analytics, custom aliases, link expiration, and per-creator access control—built with **FastAPI**, **PostgreSQL**, and **React + Vite**.

---

## 🛠️ What I Built

- **Backend API (`app/`)**:
  - Salted SHA-256 + Base62 short code generator (`10`-char codes, up to 5 collision retries) and custom alias support (`3–10` chars).
  - Active-link deduplication that skips expired links.
  - Real-time click counter and `last_accessed` tracking on every `302` redirect.
- **Security (`app/security.py`, `app/schemas.py`, `app/main.py`)**:
  - Blocks private/loopback/reserved IPs, `localhost`/`.local`/`.internal` hosts, self-referential `APP_HOST` URLs, and reserved paths (`api`, `health`, `docs`, `admin`, etc.).
  - Isolates link management using HMAC-SHA256 hashed `X-Owner-Token` headers and constant-time `ADMIN_API_KEY` verification.
  - Per-IP sliding-window rate limiting (`SlidingWindowRateLimiter`), strict CSP, and security headers.
- **Frontend (`frontend/`)**:
  - React 19 + Vite 8 workspace with a `FaultyTerminal` WebGL backdrop (`#2e775e` theme).
  - Persists `X-Owner-Token` and created codes in `localStorage` for instant link creation, analytics inspection, copying, and deletion.

---

## 🔄 How It Works

1. **Shorten**: Frontend sends `POST /api/shorten` with the target URL and `X-Owner-Token`.
2. **Validate & Store**: Backend validates the URL against SSRF/reserved rules, generates a unique Base62 code, and saves `urls` + `analytics` rows in PostgreSQL.
3. **Redirect & Track**: Visiting `GET /{short_code}` checks expiration (`410` if expired), increments `click_count`, and returns a `302` redirect.
4. **Manage**: Creators (or admins) can view details, inspect analytics, or delete links (`DELETE /api/urls/{short_code}`).

---

## 🏗️ Architecture

```mermaid
flowchart LR
    U["Browser (React + Vite)"] -->|"POST /api/shorten, GET/DELETE /api/urls"| A["FastAPI Backend"]
    U -->|"GET /{short_code} (302 Redirect)"| A
    A -->|"Security: Rate Limit, SSRF, HMAC Token"| A
    A -->|"SQLAlchemy ORM"| D[("PostgreSQL (urls & analytics)")]
```

---

## 🧪 Tests & Verification

| Check | Scope | Result |
|---|---|---|
| `pytest -v` (`tests/test_api.py`) | Shortening, redirects, expiration, SSRF/IP blocking, owner isolation, rate limits | ✅ **52 / 52 Passed** |
| `npm run lint` (`frontend/`) | ESLint across React files | ✅ **Passed** |
| `npm run build` (`frontend/`) | Production Vite bundle | ✅ **Passed** |

---

## 🚀 Download & Run

Clone the repository from GitHub:
- **Repository**: [github.com/Karthih2/url-shortener](https://github.com/Karthih2/url-shortener)

```bash
git clone https://github.com/Karthih2/url-shortener.git
cd url-shortener
```

**Backend:**
```bash
python -m venv .venv
pip install -r requirements.txt
cp .env.example .env   # Add DB_URL, ADMIN_API_KEY, OWNER_TOKEN_SECRET
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

---

<div align="center">

<p>Built with FastAPI, PostgreSQL & React</p>

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:235e4a,100:2e775e&height=110&section=footer&animation=twinkling" width="100%"/>

</div>

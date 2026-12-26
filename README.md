# Twiggy Genie — Order Food From Any AI Assistant, Over MCP

Full-stack food delivery AI assistant built with **FastAPI**, **SQLite**, the **official Python MCP SDK (Streamable HTTP)**, **Gemini API** (behind a swappable `LLMProvider` interface), and **Next.js + TypeScript + Tailwind CSS**.

## Architecture

```text
twiggy-genie/
├── frontend/          # Next.js + TypeScript + Tailwind CSS (Genie Web App)
├── backend/           # FastAPI REST API, shared commerce services, SQLite DB, AI agent
├── mcp_server/        # Official Python MCP SDK server (Streamable HTTP + Bearer auth)
├── dataset/           # Competition dataset (120 restaurants, 3,000 dishes, 40 intents)
├── scripts/           # Production startup scripts for Render
├── DATABASE.md        # Schema, ER diagram, migrations, and allergen safety design
├── MCP_SETUP.md       # Remote MCP setup, auth flow, and external client config
└── DEPLOYMENT.md      # Vercel + Render + PostgreSQL deployment guide
```

**Core engineering guarantees:**
- **Shared service layer:** Both FastAPI REST routes and MCP tools call `backend/app/services/*`.
- **Per-user auth & isolation:** Bearer tokens (HS256 session tokens or revocable `twg_...` personal tokens). No MCP tool accepts `user_id`.
- **Conservative allergen safety:** `dishes.allergen_info_known = 0` is **never** treated as allergen-free.
- **Closed-restaurant blocking:** Restaurants with `is_open: false` (9 in dataset) cannot accept orders.
- **Explicit order confirmation:** Two-step `prepare_order` → single-use `confirmation_token` → `place_order`, with extra confirmation required above ₹2,000.
- **Real delivery ETA:** Haversine distance + road factor + `prep_minutes` + pickup buffer; returns `null` when coordinates are absent.
- **Prompt-injection defense:** Restaurant descriptions (8 contain embedded injections) are treated strictly as untrusted data.

## Quick Start (Local)

```bash
# 1. Seed SQLite database (from backend/)
cd backend
python -m app.db.seed --rebuild

# 2. Run Commerce API + AI Chat SSE (set GEMINI_API_KEY to enable chat)
set GEMINI_API_KEY=your_key_here
python -m uvicorn app.main:app --reload --port 8000
# Swagger UI: http://127.0.0.1:8000/docs

# 3. (Optional) Run standalone remote MCP server (from repo root)
python -m mcp_server
# MCP endpoint: http://127.0.0.1:8001/mcp | Health: http://127.0.0.1:8001/health

# 4. Run Genie Web App
cd frontend
npm install
npm run dev
# App: http://localhost:3000
```

## Verification Tests

```bash
# Backend database, Commerce API, and AI orchestration tests (18 tests)
python -m unittest discover -s backend/tests -v

# MCP Server end-to-end Streamable HTTP client tests (2 tests, all 17 tools)
python -m unittest discover -s mcp_server/tests -v

# Frontend TypeScript & production build
cd frontend && npm run build
```

## Documentation
- [DATABASE.md](DATABASE.md) — Normalized schema, ER diagram, migrations, missing-data policy.
- [MCP_SETUP.md](MCP_SETUP.md) — Connecting external AI assistants over Streamable HTTP with Bearer auth.
- [DEPLOYMENT.md](DEPLOYMENT.md) — Deploying to Vercel, Render, and PostgreSQL.

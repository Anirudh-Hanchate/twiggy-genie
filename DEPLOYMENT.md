# Twiggy Genie — Production Deployment Guide

This guide covers deploying:
- **Frontend (`frontend/`)** → **Vercel**
- **Commerce API (`backend/`)** → **Render Web Service**
- **Remote MCP Server (`mcp_server/`)** → **Render Web Service (Streamable HTTP)**
- **Database** → **Render PostgreSQL** (provisioned in `render.yaml`)

> **Honest status note:** The repository's current data-access queries (`backend/app/db/` and `backend/app/services/`) use **SQLite** syntax (`?` placeholders, `PRAGMA`, `strftime`). `render.yaml` provisions PostgreSQL and injects `DATABASE_URL` with `psycopg[binary]` installed, but switching live queries from SQLite to PostgreSQL requires updating those service queries to PostgreSQL dialect (`%s` placeholders, `NOW()`, `SERIAL`) before pointing production traffic at Postgres. Do **not** assume Postgres works without completing that query-dialect migration first. For immediate single-instance Render testing, you can attach a persistent disk for `TWIGGY_DB_PATH=/var/data/twiggy.db`.

---

## 1. Environment Variables

### Backend (`twiggy-commerce-api` on Render)

| Variable | Required | Example / Default | Purpose |
| --- | --- | --- | --- |
| `TWIGGY_SECRET_KEY` | Yes | Auto-generated random string | Signs HS256 bearer tokens (must match MCP server) |
| `TWIGGY_CORS_ORIGINS` | Yes | `https://your-app.vercel.app` | Allowed frontend origin(s), comma-separated (no wildcard `*`) |
| `GEMINI_API_KEY` | Yes (for Genie chat) | From Google AI Studio | Enables Gemini tool-calling chat (`POST /api/v1/chat/stream`) |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Gemini model ID |
| `TWIGGY_MCP_SERVER_URL` | No | `https://twiggy-mcp-server.onrender.com/mcp` | Remote MCP endpoint for Genie agent (leave blank for in-process ASGI MCP) |
| `TWIGGY_DB_PATH` | No | `backend/data/twiggy.db` | SQLite DB file path |
| `DATABASE_URL` | Render Postgres | Injected from `twiggy-postgres` | PostgreSQL connection string |
| `TWIGGY_LOG_LEVEL` | No | `INFO` | Logging verbosity |
| `TWIGGY_TOKEN_TTL_HOURS` | No | `24` | Session token lifetime |
| `TWIGGY_DELIVERY_FEE_RUPEES` | No | `40` | Flat delivery fee below threshold |
| `TWIGGY_FREE_DELIVERY_THRESHOLD` | No | `500` | Subtotal threshold for free delivery |
| `TWIGGY_TAX_RATE` | No | `0.05` | Tax rate (5%) |
| `TWIGGY_HIGH_VALUE_THRESHOLD` | No | `2000` | Extra confirmation required above ₹2,000 |

### MCP Server (`twiggy-mcp-server` on Render)

| Variable | Required | Example / Default | Purpose |
| --- | --- | --- | --- |
| `TWIGGY_SECRET_KEY` | Yes | Same value as API | Validates HS256 access tokens |
| `TWIGGY_MCP_HOST` | Yes | `0.0.0.0` | Public bind host |
| `PORT` | Auto (Render) | `8001` | Listening port |
| `TWIGGY_DB_PATH` / `DATABASE_URL` | Yes | Shared DB | Must match Commerce API database |
| `TWIGGY_LOG_LEVEL` | No | `INFO` | Logging verbosity |

### Frontend (`frontend/` on Vercel)

| Variable | Required | Example | Purpose |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | Yes | `https://twiggy-commerce-api.onrender.com` | Public base URL of FastAPI Commerce API |

---

## 2. Step-by-Step Deployment

### A. Push to GitHub (Secrets Check)
1. Confirm `.env` and `backend/data/*.db` are **not** staged (covered by `.gitignore`).
2. Copy `.env.example` → `.env` locally only. Never commit real keys.

### B. Deploy Backend & MCP Server on Render
1. In Render Dashboard: **New → Blueprint**.
2. Select your GitHub repository containing [`render.yaml`](render.yaml).
3. Fill in the prompted secrets:
   - `GEMINI_API_KEY`
   - `TWIGGY_CORS_ORIGINS` (your Vercel URL, e.g. `https://twiggy-genie.vercel.app`)
   - `TWIGGY_SECRET_KEY` on `twiggy-mcp-server` (copy the exact value generated for `twiggy-commerce-api`)
4. Deploy. `scripts/start_api.sh` automatically runs migrations and seeds the dataset idempotently on startup (`python -m app.db.seed`).

### C. Deploy Frontend on Vercel
1. In Vercel Dashboard: **Add New → Project**.
2. Select the repository and set **Root Directory** to `frontend`.
3. Add environment variable `NEXT_PUBLIC_API_URL` pointing to your Render Commerce API URL (no trailing slash).
4. Deploy (uses [`frontend/vercel.json`](frontend/vercel.json)).
5. After Vercel assigns the public domain, update `TWIGGY_CORS_ORIGINS` on Render to that exact URL and redeploy the API.

---

## 3. Post-Deployment Verification (Run Against Your Live URLs)

```bash
# 1. API health & Swagger
curl -i https://twiggy-commerce-api.onrender.com/health
curl -i "https://twiggy-commerce-api.onrender.com/api/v1/restaurants?city=Bengaluru&open_only=true&limit=3"

# 2. MCP health (public)
curl -i https://twiggy-mcp-server.onrender.com/health

# 3. MCP auth enforcement (must return 401 without Bearer token)
curl -i -X POST https://twiggy-mcp-server.onrender.com/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize"}'

# 4. Verify live menu & dish IDs preserved
curl -s https://twiggy-commerce-api.onrender.com/api/v1/restaurants/R001/menu | head -c 400
```

> **Verification status:** All services, builds, and Streamable HTTP MCP client tests are verified **locally**. Live public URLs have **not** been deployed or probed yet because cloud deployment requires your GitHub, Render, and Vercel accounts.

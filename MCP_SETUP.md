# Twiggy Genie — MCP Server Setup Guide

The Twiggy MCP Server exposes Twiggy's food ordering capabilities over **Streamable HTTP** using the official Python MCP SDK (`mcp>=2.0.0`). Every tool routes directly through the shared Commerce backend service layer (`backend/app/services/*`).

## 1. Running the MCP Server Locally

From the repository root:

```bash
# Ensure the database is seeded first
cd backend
python -m app.db.seed
cd ..

# Start the remote MCP server over Streamable HTTP (default port 8001)
python -m mcp_server
```

Endpoints:
- **MCP Streamable HTTP endpoint:** `http://127.0.0.1:8001/mcp`
- **Health check (public):** `http://127.0.0.1:8001/health`

Environment variables:
- `TWIGGY_MCP_HOST` (default: `127.0.0.1`)
- `TWIGGY_MCP_PORT` (default: `8001`)
- `TWIGGY_DB_PATH` (default: `backend/data/twiggy.db`)
- `TWIGGY_SECRET_KEY` (must match the Commerce API secret key if using HS256 login tokens)
- `TWIGGY_LOG_LEVEL` (default: `INFO`)

---

## 2. How Authentication Works

Every request to `/mcp` must include an `Authorization: Bearer <token>` header:

1. **Issue a revocable personal token** via the Commerce API:
   - Log in or register via `POST /api/v1/auth/register` or `POST /api/v1/auth/login`.
   - Call `POST /api/v1/auth/tokens` with `{"label": "my-ai-assistant", "expires_in_days": 30}`.
   - Save the returned `twg_...` token (shown once; stored only as a SHA-256 hash in SQLite `auth_tokens`).
2. **Client sends the token** on every HTTP request to `/mcp` in the `Authorization` header:
   ```text
   Authorization: Bearer twg_xxxxxxxxxxxxxxxxxxxxxxxx
   ```
3. **Server validates the token** in `BearerAuthMiddleware` ([mcp_server/auth.py](mcp_server/auth.py)) before the MCP session/tool executes:
   - Missing, invalid, expired, or revoked tokens immediately receive **`401 Unauthorized`** with a `WWW-Authenticate: Bearer` header.
   - Both revocable personal tokens (`twg_...`) and signed HS256 access tokens from `/api/v1/auth/login` are supported.
4. **No tool accepts `user_id`:** The verified user object is stored in a per-request `ContextVar`. An AI assistant cannot impersonate another user or access another user's cart, confirmation token, or orders.

---

## 3. Connecting External AI Assistants

Any MCP client supporting **Streamable HTTP** and custom headers can connect:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://127.0.0.1:8001/mcp",
      "transport": "streamable-http",
      "headers": {
        "Authorization": "Bearer twg_YOUR_PERSONAL_TOKEN"
      }
    }
  }
}
```

### Python MCP Client Example

```python
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def main():
    async with httpx2.AsyncClient(
        headers={"Authorization": "Bearer twg_YOUR_PERSONAL_TOKEN"}
    ) as http_client:
        async with streamable_http_client(
            "http://127.0.0.1:8001/mcp", http_client=http_client
        ) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                print([t.name for t in tools.tools])
```

---

## 4. Exposed MCP Tools

> **Note on tool names:** `get_menu` and `add_to_cart` are confirmed verbatim from `dataset/README.md`. The full official competition problem statement was not present in the workspace, so the remaining commerce tools use clear, consistent names mapped 1:1 to `backend/app/services/*`.

| Tool | Auth | Purpose |
| --- | --- | --- |
| `search_restaurants` | Required | Filter restaurants by city, cuisine, open status, rating, price band, query |
| `get_restaurant` | Required | Get restaurant details by ID (e.g. `R001`) |
| `get_menu` | Required | Get menu for a restaurant ID (e.g. `R001`) with dietary/allergen/price filters |
| `search_dishes` | Required | Search dishes across restaurants (diet, Jain, allergens, spice 0–5, price, prep time) |
| `get_dish` | Required | Get full details for a dish ID (e.g. `D0001`) |
| `get_user_profile` | Required | Fetch authenticated user's profile, allergens, and saved addresses |
| `get_cart` | Required | Retrieve user's active cart with authoritative totals |
| `add_to_cart` | Required | Add dish (e.g. `D0001`) to cart; blocks closed restaurants (`is_open = false`) |
| `update_cart_item` | Required | Update quantity (`>= 1`) of a dish in cart |
| `remove_from_cart` | Required | Remove a dish from cart |
| `clear_cart` | Required | Clear all items from cart |
| `prepare_order` | Required | Validate cart, compute charges & real ETA, return single-use `confirmation_token` |
| `place_order` | Required | Place order only with valid token + `confirmed=true` (+ `high_value_confirmed=true` if > ₹2,000) |
| `list_orders` | Required | List authenticated user's order history |
| `get_order` | Required | Get order details (strictly scoped to owner) |
| `advance_order_status` | Required | Simulate next realistic order status transition |
| `cancel_order` | Required | Cancel order only before preparation starts |

---

## 5. Verification Tests

Run from the repository root:

```bash
python -m unittest discover -s mcp_server/tests -v
```

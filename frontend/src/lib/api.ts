import type {
  Address,
  AuthResponse,
  Cart,
  CreatedPersonalToken,
  DietType,
  Dish,
  Order,
  PrepareOrderResponse,
  Restaurant,
  UserProfile,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;

  if (!res.ok) {
    const errMsg =
      data?.error?.message ||
      (typeof data?.detail === "string" ? data.detail : null) ||
      `Request failed (${res.status})`;
    const errCode = data?.error?.code || "http_error";
    throw new ApiError(errMsg, res.status, errCode);
  }

  return data as T;
}

export const api = {
  register(payload: {
    email: string;
    password: string;
    name: string;
    city?: string;
    diet?: DietType;
    allergens?: string[];
    budget?: number;
  }) {
    return request<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(email: string, password: string) {
    return request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },

  me(token: string) {
    return request<UserProfile>("/api/v1/auth/me", {}, token);
  },

  updateProfile(
    token: string,
    payload: {
      name?: string;
      city?: string | null;
      diet?: DietType | null;
      allergens?: string[];
      budget?: number | null;
    }
  ) {
    return request<UserProfile>(
      "/api/v1/auth/profile",
      { method: "PATCH", body: JSON.stringify(payload) },
      token
    );
  },

  createPersonalToken(token: string, label: string) {
    return request<CreatedPersonalToken>(
      "/api/v1/auth/tokens",
      { method: "POST", body: JSON.stringify({ label, expires_in_days: 30 }) },
      token
    );
  },

  listAddresses(token: string) {
    return request<Address[]>("/api/v1/addresses", {}, token);
  },

  createAddress(
    token: string,
    payload: {
      label: string;
      address_text: string;
      city: string;
      lat?: number | null;
      lng?: number | null;
      is_default?: boolean;
    }
  ) {
    return request<Address>(
      "/api/v1/addresses",
      { method: "POST", body: JSON.stringify(payload) },
      token
    );
  },

  deleteAddress(token: string, addressId: string) {
    return request<void>(`/api/v1/addresses/${addressId}`, { method: "DELETE" }, token);
  },

  listRestaurants(params: Record<string, string | number | boolean | undefined> = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<{ items: Restaurant[]; total: number }>(
      `/api/v1/restaurants?${qs.toString()}`
    );
  },

  getMenu(restaurantId: string) {
    return request<{ restaurant: Restaurant; items: Dish[]; total: number }>(
      `/api/v1/restaurants/${restaurantId}/menu`
    );
  },

  searchDishes(params: Record<string, string | number | boolean | undefined> = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<{
      items: Dish[];
      total: number;
      excluded_unknown_allergen_count: number;
      ingredients_data_available: boolean;
    }>(`/api/v1/dishes/search?${qs.toString()}`);
  },

  getCart(token: string) {
    return request<Cart>("/api/v1/cart", {}, token);
  },

  addToCart(token: string, dishId: string, quantity = 1, replaceCart = false) {
    return request<Cart>(
      "/api/v1/cart/items",
      {
        method: "POST",
        body: JSON.stringify({
          dish_id: dishId,
          quantity,
          replace_cart: replaceCart,
        }),
      },
      token
    );
  },

  updateCartItem(token: string, dishId: string, quantity: number) {
    return request<Cart>(
      `/api/v1/cart/items/${dishId}`,
      { method: "PATCH", body: JSON.stringify({ quantity }) },
      token
    );
  },

  removeCartItem(token: string, dishId: string) {
    return request<Cart>(`/api/v1/cart/items/${dishId}`, { method: "DELETE" }, token);
  },

  clearCart(token: string) {
    return request<Cart>("/api/v1/cart", { method: "DELETE" }, token);
  },

  prepareOrder(token: string, addressId?: string | null) {
    return request<PrepareOrderResponse>(
      "/api/v1/orders/prepare",
      { method: "POST", body: JSON.stringify({ address_id: addressId || null }) },
      token
    );
  },

  placeOrder(
    token: string,
    payload: {
      confirmation_token: string;
      confirmed: boolean;
      high_value_confirmed: boolean;
    }
  ) {
    return request<Order>(
      "/api/v1/orders",
      { method: "POST", body: JSON.stringify(payload) },
      token
    );
  },

  listOrders(token: string) {
    return request<{ items: Order[]; total: number }>("/api/v1/orders", {}, token);
  },

  advanceOrderStatus(token: string, orderId: string) {
    return request<Order>(
      `/api/v1/orders/${orderId}/advance-status`,
      { method: "POST" },
      token
    );
  },

  cancelOrder(token: string, orderId: string) {
    return request<Order>(`/api/v1/orders/${orderId}/cancel`, { method: "POST" }, token);
  },
};

export interface StreamHandlers {
  onTextDelta: (delta: string) => void;
  onToolStart: (payload: { name: string; arguments: Record<string, unknown> }) => void;
  onToolResult: (payload: {
    name: string;
    arguments: Record<string, unknown>;
    ok: boolean;
    result: unknown;
    duration_ms: number;
  }) => void;
  onCartUpdated: () => void;
  onOrderPrepared: (preview: PrepareOrderResponse) => void;
  onOrderPlaced: (order: Order) => void;
  onError: (message: string) => void;
  onDone: () => void;
}

export async function streamChat(
  token: string,
  message: string,
  history: { role: "user" | "assistant"; content: string }[],
  handlers: StreamHandlers
) {
  const res = await fetch(`${API_BASE}/api/v1/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, history }),
  });

  if (!res.ok) {
    const errText = await res.text();
    let msg = `Chat stream failed (${res.status})`;
    try {
      const parsed = JSON.parse(errText);
      msg = parsed?.error?.message || msg;
    } catch {
      // keep default
    }
    handlers.onError(msg);
    handlers.onDone();
    return;
  }

  const reader = res.body?.getReader();
  if (!reader) {
    handlers.onError("Streaming body unavailable.");
    handlers.onDone();
    return;
  }

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const block of parts) {
      const lines = block.split("\n");
      let event = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;

      let data: Record<string, unknown>;
      try {
        data = JSON.parse(dataStr);
      } catch {
        continue;
      }

      if (event === "text_delta" && typeof data.delta === "string") {
        handlers.onTextDelta(data.delta);
      } else if (event === "tool_start") {
        handlers.onToolStart(data as { name: string; arguments: Record<string, unknown> });
      } else if (event === "tool_result") {
        handlers.onToolResult(
          data as {
            name: string;
            arguments: Record<string, unknown>;
            ok: boolean;
            result: unknown;
            duration_ms: number;
          }
        );
      } else if (event === "cart_updated") {
        handlers.onCartUpdated();
      } else if (event === "order_prepared" && data.preview) {
        handlers.onOrderPrepared(data.preview as PrepareOrderResponse);
      } else if (event === "order_placed" && data.order) {
        handlers.onOrderPlaced(data.order as Order);
      } else if (event === "error") {
        handlers.onError(String(data.message || "An error occurred."));
      } else if (event === "done") {
        handlers.onDone();
      }
    }
  }
}

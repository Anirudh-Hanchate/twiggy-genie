"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Compass,
  LogOut,
  MessageSquare,
  Package,
  Send,
  ShoppingBag,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { api, ApiError, streamChat } from "@/lib/api";
import type {
  Address,
  AuthResponse,
  Cart,
  ChatMessage,
  Dish,
  Order,
  PrepareOrderResponse,
  Restaurant,
  ToolExecutionEvent,
  UserProfile,
} from "@/lib/types";
import { AuthModal } from "@/components/AuthModal";
import { CartSidebar } from "@/components/CartSidebar";
import { ChatText } from "@/components/ChatText";
import { CheckoutModal } from "@/components/CheckoutModal";
import { ExploreView } from "@/components/ExploreView";
import { OrdersView } from "@/components/OrdersView";
import { ProfileModal } from "@/components/ProfileModal";
import { DishCard, RestaurantCard } from "@/components/RecommendationCards";
import { ToolTimeline } from "@/components/ToolTimeline";

const TOKEN_STORAGE_KEY = "twiggy_genie_token";

const SUGGESTED_PROMPTS = [
  "Find spicy vegetarian dishes under ₹300 in Bengaluru without peanuts",
  "Show me Jain-friendly options in Mumbai",
  "Show the menu for R001",
  "What's in my cart right now?",
];

function extractCardsFromToolResult(
  toolName: string,
  result: unknown
): { restaurants?: Restaurant[]; dishes?: Dish[] } {
  if (!result || typeof result !== "object") return {};
  const payload = result as { ok?: boolean; data?: Record<string, unknown> };
  if (!payload.ok || !payload.data) return {};

  if (toolName === "search_restaurants" && Array.isArray(payload.data.items)) {
    return { restaurants: (payload.data.items as Restaurant[]).slice(0, 6) };
  }
  if (toolName === "get_restaurant" && payload.data.id) {
    return { restaurants: [payload.data as unknown as Restaurant] };
  }
  if (
    (toolName === "search_dishes" || toolName === "get_menu") &&
    Array.isArray(payload.data.items)
  ) {
    const rest = payload.data.restaurant as Restaurant | undefined;
    const dishes = (payload.data.items as Dish[]).slice(0, 6).map((d) => ({
      ...d,
      restaurant_name: d.restaurant_name || rest?.name,
      restaurant_is_open:
        d.restaurant_is_open !== undefined ? d.restaurant_is_open : rest?.is_open,
    }));
    return { dishes };
  }
  return {};
}

export default function HomePage() {
  const [tab, setTab] = useState<"chat" | "explore" | "orders">("chat");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [latestOrderId, setLatestOrderId] = useState<string | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);

  const [cartOpenMobile, setCartOpenMobile] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [profileModalOpen, setProfileModalOpen] = useState(false);
  const [checkoutPreview, setCheckoutPreview] = useState<PrepareOrderResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const chatEndRef = useRef<HTMLDivElement>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((prev) => (prev === msg ? null : prev)), 5000);
  }, []);

  const refreshCart = useCallback(async (activeToken: string) => {
    try {
      const c = await api.getCart(activeToken);
      setCart(c);
    } catch {
      // ignore if signed out
    }
  }, []);

  const refreshOrders = useCallback(async (activeToken: string) => {
    try {
      const o = await api.listOrders(activeToken);
      setOrders(o.items);
    } catch {
      // ignore
    }
  }, []);

  const refreshAddresses = useCallback(async (activeToken: string) => {
    try {
      const a = await api.listAddresses(activeToken);
      setAddresses(a);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem(TOKEN_STORAGE_KEY) : null;
    if (!saved) return;
    api
      .me(saved)
      .then((profile) => {
        setToken(saved);
        setUser(profile);
        refreshCart(saved);
        refreshOrders(saved);
        refreshAddresses(saved);
      })
      .catch(() => {
        localStorage.removeItem(TOKEN_STORAGE_KEY);
      });
  }, [refreshAddresses, refreshCart, refreshOrders]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function handleAuthSuccess(auth: AuthResponse) {
    localStorage.setItem(TOKEN_STORAGE_KEY, auth.access_token);
    setToken(auth.access_token);
    setUser(auth.user);
    setAuthModalOpen(false);
    refreshCart(auth.access_token);
    refreshOrders(auth.access_token);
    refreshAddresses(auth.access_token);
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
    setAddresses([]);
    setMessages([]);
    setCheckoutPreview(null);
    setLatestOrderId(null);
  }

  async function handleAddDish(dish: Dish) {
    if (!token) {
      setAuthModalOpen(true);
      return;
    }
    setBusy(true);
    try {
      const updated = await api.addToCart(token, dish.id, 1, false);
      setCart(updated);
      showToast(`Added ${dish.name} (${dish.id}) to cart.`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "different_restaurant") {
        const confirmReplace = window.confirm(
          "Your cart has items from another restaurant. Clear your cart and add this item instead?"
        );
        if (confirmReplace) {
          try {
            const replaced = await api.addToCart(token, dish.id, 1, true);
            setCart(replaced);
            showToast(`Cart switched to ${dish.restaurant_name || "new restaurant"}.`);
          } catch (e2) {
            showToast(e2 instanceof Error ? e2.message : "Could not add item.");
          }
        }
      } else {
        showToast(err instanceof Error ? err.message : "Could not add item to cart.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateQty(dishId: string, quantity: number) {
    if (!token) return;
    setBusy(true);
    try {
      setCart(await api.updateCartItem(token, dishId, quantity));
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to update quantity.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveItem(dishId: string) {
    if (!token) return;
    setBusy(true);
    try {
      setCart(await api.removeCartItem(token, dishId));
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to remove item.");
    } finally {
      setBusy(false);
    }
  }

  async function handleClearCart() {
    if (!token) return;
    setBusy(true);
    try {
      setCart(await api.clearCart(token));
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to clear cart.");
    } finally {
      setBusy(false);
    }
  }

  async function handleOpenCheckout() {
    if (!token) {
      setAuthModalOpen(true);
      return;
    }
    setBusy(true);
    try {
      const defaultAddr = addresses.find((a) => a.is_default) || addresses[0];
      const preview = await api.prepareOrder(token, defaultAddr?.id);
      setCheckoutPreview(preview);
      setCartOpenMobile(false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Checkout validation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmOrder(highValueConfirmed: boolean) {
    if (!token || !checkoutPreview) return;
    setBusy(true);
    try {
      const placed = await api.placeOrder(token, {
        confirmation_token: checkoutPreview.confirmation_token,
        confirmed: true,
        high_value_confirmed: highValueConfirmed,
      });
      setCheckoutPreview(null);
      setLatestOrderId(placed.id);
      await Promise.all([refreshCart(token), refreshOrders(token)]);
      setTab("orders");
      showToast(`Order ${placed.id} placed successfully!`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not place order.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAdvanceOrder(orderId: string) {
    if (!token) return;
    setBusy(true);
    try {
      await api.advanceOrderStatus(token, orderId);
      await refreshOrders(token);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not advance order status.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancelOrder(orderId: string) {
    if (!token) return;
    setBusy(true);
    try {
      await api.cancelOrder(token, orderId);
      await refreshOrders(token);
      showToast(`Order ${orderId} cancelled.`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not cancel order.");
    } finally {
      setBusy(false);
    }
  }

  async function sendChatMessage(textOverride?: string) {
    const prompt = (textOverride ?? input).trim();
    if (!prompt || isStreaming) return;
    if (!token) {
      setAuthModalOpen(true);
      return;
    }

    setTab("chat");
    setInput("");
    setIsStreaming(true);

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: prompt,
    };
    const assistantId = `a_${Date.now()}`;
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      tools: [],
      restaurants: [],
      dishes: [],
      streaming: true,
    };

    const history = messages
      .filter((m) => m.content)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg, assistantMsg]);

    const updateAssistant = (updater: (m: ChatMessage) => ChatMessage) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantId ? updater(m) : m))
      );
    };

    await streamChat(token, prompt, history, {
      onTextDelta: (delta) => {
        updateAssistant((m) => ({ ...m, content: m.content + delta }));
      },
      onToolStart: ({ name, arguments: args }) => {
        const evt: ToolExecutionEvent = {
          id: `t_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          name,
          arguments: args,
          status: "running",
        };
        updateAssistant((m) => ({ ...m, tools: [...(m.tools || []), evt] }));
      },
      onToolResult: ({ name, arguments: args, ok, result, duration_ms }) => {
        const cards = extractCardsFromToolResult(name, result);
        updateAssistant((m) => {
          const tools = [...(m.tools || [])];
          const idx = tools.findIndex((t) => t.name === name && t.status === "running");
          if (idx >= 0) {
            tools[idx] = {
              ...tools[idx],
              arguments: args,
              status: ok ? "success" : "error",
              result,
              duration_ms,
            };
          } else {
            tools.push({
              id: `t_${Date.now()}`,
              name,
              arguments: args,
              status: ok ? "success" : "error",
              result,
              duration_ms,
            });
          }
          return {
            ...m,
            tools,
            restaurants: cards.restaurants?.length
              ? cards.restaurants
              : m.restaurants,
            dishes: cards.dishes?.length ? cards.dishes : m.dishes,
          };
        });
      },
      onCartUpdated: () => {
        refreshCart(token);
      },
      onOrderPrepared: (preview) => {
        setCheckoutPreview(preview);
      },
      onOrderPlaced: (order) => {
        setLatestOrderId(order.id);
        refreshCart(token);
        refreshOrders(token);
        setTab("orders");
      },
      onError: (msg) => {
        updateAssistant((m) => ({ ...m, error: msg }));
      },
      onDone: () => {
        updateAssistant((m) => ({ ...m, streaming: false }));
        setIsStreaming(false);
      },
    });
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-canvas">
      {/* Header */}
      <header className="z-20 flex shrink-0 items-center justify-between gap-3 border-b border-zinc-200 bg-white px-4 py-2.5 shadow-sm">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-extrabold tracking-tight text-zinc-900">
              Twiggy Genie
            </h1>
            <p className="text-[10px] font-medium text-zinc-500">
              AI Food Ordering over MCP
            </p>
          </div>
        </div>

        <nav className="flex items-center gap-1 rounded-xl bg-zinc-100 p-1 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setTab("chat")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
              tab === "chat" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Genie Chat</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("explore")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
              tab === "explore" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
            }`}
          >
            <Compass className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Explore</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("orders")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
              tab === "orders" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
            }`}
          >
            <Package className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Orders</span>
            {orders.length > 0 && (
              <span className="rounded-full bg-brand-100 px-1.5 text-[10px] text-brand-700">
                {orders.length}
              </span>
            )}
          </button>
        </nav>

        <div className="flex items-center gap-2">
          {user ? (
            <>
              <button
                type="button"
                onClick={() => setProfileModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-xs font-semibold text-zinc-700 hover:border-brand-200 hover:bg-brand-50"
              >
                <User className="h-3.5 w-3.5 text-brand-500" />
                <span className="hidden md:inline">{user.name}</span>
                {user.city && (
                  <span className="hidden text-[10px] text-zinc-400 lg:inline">
                    • {user.city}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="rounded-xl border border-zinc-200 p-1.5 text-zinc-500 hover:bg-zinc-100"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => setAuthModalOpen(true)}
              className="rounded-xl bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800"
            >
              Sign In
            </button>
          )}

          <button
            type="button"
            onClick={() => setCartOpenMobile(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white lg:hidden"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            {cart?.item_count || 0}
          </button>
        </div>
      </header>

      {/* Main Content + Desktop Cart Sidebar */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <main className="relative flex min-w-0 flex-1 flex-col overflow-hidden">
          {toast && (
            <div className="fixed bottom-4 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-xl bg-zinc-900 px-4 py-2.5 text-xs font-medium text-white shadow-lg">
              <AlertCircle className="h-4 w-4 text-brand-500" />
              <span>{toast}</span>
              <button type="button" onClick={() => setToast(null)}>
                <X className="h-3.5 w-3.5 text-zinc-400" />
              </button>
            </div>
          )}

          {tab === "chat" && (
            <div className="flex min-h-0 flex-1 flex-col">
              <div className="scrollbar-thin flex-1 overflow-y-auto px-4 py-5 md:px-8">
                {messages.length === 0 ? (
                  <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-10 text-center">
                    <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-600 text-white shadow-lg">
                      <Sparkles className="h-7 w-7" />
                    </div>
                    <h2 className="text-2xl font-extrabold tracking-tight text-zinc-900 md:text-3xl">
                      What are you craving today?
                    </h2>
                    <p className="mt-2 max-w-md text-sm text-zinc-500">
                      Chat with Twiggy Genie. Every search, menu lookup, cart edit, and order
                      runs transparently over real MCP tools with conservative allergen safety.
                    </p>
                    <div className="mt-6 grid w-full grid-cols-1 gap-2 sm:grid-cols-2">
                      {SUGGESTED_PROMPTS.map((p) => (
                        <button
                          key={p}
                          type="button"
                          onClick={() => sendChatMessage(p)}
                          className="rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-left text-xs font-medium text-zinc-700 shadow-sm transition hover:border-brand-300 hover:bg-brand-50/50"
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="mx-auto max-w-3xl space-y-5">
                    {messages.map((msg) => (
                      <div
                        key={msg.id}
                        className={`flex ${
                          msg.role === "user" ? "justify-end" : "justify-start"
                        }`}
                      >
                        {msg.role === "user" ? (
                          <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-zinc-900 px-4 py-2.5 text-sm text-white shadow-sm">
                            {msg.content}
                          </div>
                        ) : (
                          <div className="w-full max-w-[95%] rounded-2xl rounded-bl-sm border border-zinc-200 bg-white p-4 shadow-sm">
                            {msg.tools && msg.tools.length > 0 && (
                              <ToolTimeline tools={msg.tools} />
                            )}

                            {msg.error && (
                              <div className="mb-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                                {msg.error}
                              </div>
                            )}

                            {msg.content ? (
                              <ChatText content={msg.content} />
                            ) : msg.streaming && !msg.error ? (
                              <span className="animate-pulse text-sm text-zinc-400">
                                Thinking with MCP tools...
                              </span>
                            ) : null}

                            {msg.restaurants && msg.restaurants.length > 0 && (
                              <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                                {msg.restaurants.map((r) => (
                                  <RestaurantCard
                                    key={r.id}
                                    restaurant={r}
                                    onViewMenu={(rest) =>
                                      sendChatMessage(`Show me the menu for ${rest.id}`)
                                    }
                                  />
                                ))}
                              </div>
                            )}

                            {msg.dishes && msg.dishes.length > 0 && (
                              <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                                {msg.dishes.map((d) => (
                                  <DishCard
                                    key={d.id}
                                    dish={d}
                                    userAllergens={user?.allergens || []}
                                    onAdd={handleAddDish}
                                    busy={busy}
                                  />
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                    <div ref={chatEndRef} />
                  </div>
                )}
              </div>

              {/* Chat Input Bar */}
              <div className="shrink-0 border-t border-zinc-200 bg-white p-3 md:px-8">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    sendChatMessage();
                  }}
                  className="mx-auto flex max-w-3xl items-center gap-2"
                >
                  <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    placeholder={
                      user
                        ? "Ask Genie to find dishes, check allergens, or manage your cart..."
                        : "Sign in to chat with Twiggy Genie..."
                    }
                    className="flex-1 rounded-xl border border-zinc-200 bg-zinc-50 px-4 py-2.5 text-sm outline-none transition focus:border-brand-500 focus:bg-white"
                  />
                  <button
                    type="submit"
                    disabled={isStreaming || !input.trim()}
                    className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-40"
                    aria-label="Send message"
                  >
                    <Send className="h-4 w-4" />
                  </button>
                </form>
              </div>
            </div>
          )}

          {tab === "explore" && (
            <div className="scrollbar-thin flex-1 overflow-y-auto">
              <ExploreView
                defaultCity={user?.city || ""}
                userAllergens={user?.allergens || []}
                busy={busy}
                onAddDish={handleAddDish}
              />
            </div>
          )}

          {tab === "orders" && (
            <div className="scrollbar-thin flex-1 overflow-y-auto">
              <OrdersView
                orders={orders}
                latestOrderId={latestOrderId}
                busy={busy}
                onAdvance={handleAdvanceOrder}
                onCancel={handleCancelOrder}
                onRefresh={() => token && refreshOrders(token)}
              />
            </div>
          )}
        </main>

        {/* Desktop Fixed Cart Sidebar */}
        <div className="hidden w-[340px] shrink-0 border-l border-zinc-200 lg:block">
          <CartSidebar
            cart={cart}
            userAllergens={user?.allergens || []}
            busy={busy}
            onUpdateQty={handleUpdateQty}
            onRemove={handleRemoveItem}
            onClear={handleClearCart}
            onCheckout={handleOpenCheckout}
            isAuthenticated={!!user}
            onRequireAuth={() => setAuthModalOpen(true)}
          />
        </div>
      </div>

      {/* Mobile Cart Drawer */}
      {cartOpenMobile && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/40 lg:hidden">
          <div className="h-full w-full max-w-sm shadow-2xl">
            <CartSidebar
              cart={cart}
              userAllergens={user?.allergens || []}
              busy={busy}
              onUpdateQty={handleUpdateQty}
              onRemove={handleRemoveItem}
              onClear={handleClearCart}
              onCheckout={handleOpenCheckout}
              onCloseMobile={() => setCartOpenMobile(false)}
              isAuthenticated={!!user}
              onRequireAuth={() => {
                setCartOpenMobile(false);
                setAuthModalOpen(true);
              }}
            />
          </div>
        </div>
      )}

      {authModalOpen && (
        <AuthModal
          onSuccess={handleAuthSuccess}
          onClose={() => setAuthModalOpen(false)}
        />
      )}

      {profileModalOpen && token && user && (
        <ProfileModal
          token={token}
          user={user}
          addresses={addresses}
          onUserUpdated={setUser}
          onAddressesChanged={() => refreshAddresses(token)}
          onClose={() => setProfileModalOpen(false)}
        />
      )}

      {checkoutPreview && (
        <CheckoutModal
          preview={checkoutPreview}
          busy={busy}
          onCancel={() => setCheckoutPreview(null)}
          onConfirm={handleConfirmOrder}
        />
      )}
    </div>
  );
}

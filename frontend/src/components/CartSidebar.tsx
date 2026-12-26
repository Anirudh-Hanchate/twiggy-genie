"use client";

import { AlertTriangle, Minus, Plus, ShoppingBag, Trash2, X } from "lucide-react";
import type { Cart } from "@/lib/types";
import { AllergenBadges, VegBadge } from "./Badges";

export function CartSidebar({
  cart,
  userAllergens = [],
  busy,
  onUpdateQty,
  onRemove,
  onClear,
  onCheckout,
  onCloseMobile,
  isAuthenticated,
  onRequireAuth,
}: {
  cart: Cart | null;
  userAllergens?: string[];
  busy: boolean;
  onUpdateQty: (dishId: string, quantity: number) => void;
  onRemove: (dishId: string) => void;
  onClear: () => void;
  onCheckout: () => void;
  onCloseMobile?: () => void;
  isAuthenticated: boolean;
  onRequireAuth: () => void;
}) {
  const hasItems = !!cart && cart.items.length > 0;
  const userAllergenSet = new Set(userAllergens.map((a) => a.toLowerCase()));
  const allergenConflicts = (cart?.allergens_present || []).filter((a) =>
    userAllergenSet.has(a.toLowerCase())
  );

  return (
    <aside className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3.5">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-brand-500" />
          <h2 className="text-sm font-bold text-zinc-900">Your Cart</h2>
          {hasItems && (
            <span className="rounded-full bg-brand-100 px-2 py-0.5 text-[11px] font-semibold text-brand-700">
              {cart.item_count}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {hasItems && (
            <button
              type="button"
              disabled={busy}
              onClick={onClear}
              className="text-xs font-medium text-zinc-500 hover:text-rose-600 disabled:opacity-50"
            >
              Clear
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100 lg:hidden"
              aria-label="Close cart"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {!isAuthenticated ? (
        <div className="flex flex-1 flex-col items-center justify-center p-6 text-center">
          <div className="mb-3 rounded-2xl bg-brand-50 p-3 text-brand-500">
            <ShoppingBag className="h-6 w-6" />
          </div>
          <p className="text-sm font-semibold text-zinc-800">Sign in to use your cart</p>
          <p className="mt-1 text-xs text-zinc-500">
            Your cart is securely tied to your authenticated account.
          </p>
          <button
            type="button"
            onClick={onRequireAuth}
            className="mt-4 rounded-xl bg-brand-500 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-600"
          >
            Sign In / Register
          </button>
        </div>
      ) : !hasItems ? (
        <div className="flex flex-1 flex-col items-center justify-center p-6 text-center">
          <div className="mb-3 rounded-2xl bg-zinc-100 p-3 text-zinc-400">
            <ShoppingBag className="h-6 w-6" />
          </div>
          <p className="text-sm font-semibold text-zinc-700">Your cart is empty</p>
          <p className="mt-1 text-xs text-zinc-500">
            Ask Genie for recommendations or browse Explore to add dishes.
          </p>
        </div>
      ) : (
        <>
          <div className="scrollbar-thin flex-1 overflow-y-auto px-4 py-3">
            <div className="mb-3 rounded-xl bg-zinc-50 px-3 py-2">
              <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
                Ordering from
              </p>
              <p className="text-sm font-semibold text-zinc-900">
                {cart.restaurant_name}
              </p>
            </div>

            {(cart.has_unknown_allergens || allergenConflicts.length > 0) && (
              <div className="mb-3 rounded-xl border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-800">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
                  <div>
                    {allergenConflicts.length > 0 && (
                      <p className="font-semibold">
                        Contains profile allergens: {allergenConflicts.join(", ")}
                      </p>
                    )}
                    {cart.has_unknown_allergens && (
                      <p className="mt-0.5">
                        One or more items have unknown allergen info and cannot be guaranteed safe.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <div
                  key={item.dish_id}
                  className="rounded-xl border border-zinc-200 p-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="mb-1 flex items-center gap-1.5">
                        <VegBadge vegType={item.veg_type} />
                        <span className="font-mono text-[10px] text-zinc-400">
                          {item.dish_id}
                        </span>
                      </div>
                      <p className="text-sm font-semibold text-zinc-900">
                        {item.dish_name}
                      </p>
                      <p className="text-xs text-zinc-500">₹{item.unit_price} each</p>
                    </div>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onRemove(item.dish_id)}
                      className="rounded-lg p-1 text-zinc-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40"
                      aria-label={`Remove ${item.dish_name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="mt-2">
                    <AllergenBadges
                      known={item.allergen_info_known}
                      allergens={item.allergens}
                      userAllergens={userAllergens}
                    />
                  </div>

                  <div className="mt-2.5 flex items-center justify-between">
                    <div className="inline-flex items-center rounded-lg border border-zinc-200 bg-zinc-50">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          item.quantity <= 1
                            ? onRemove(item.dish_id)
                            : onUpdateQty(item.dish_id, item.quantity - 1)
                        }
                        className="p-1.5 text-zinc-700 hover:text-brand-600 disabled:opacity-40"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="h-3 w-3" />
                      </button>
                      <span className="min-w-[26px] text-center text-xs font-bold text-zinc-900">
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                        className="p-1.5 text-zinc-700 hover:text-brand-600 disabled:opacity-40"
                        aria-label="Increase quantity"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                    </div>
                    <span className="text-sm font-bold text-zinc-900">
                      ₹{item.line_total}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="border-t border-zinc-200 bg-zinc-50/80 p-4">
            <div className="space-y-1.5 text-xs text-zinc-600">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span className="font-medium text-zinc-900">₹{cart.charges.subtotal}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery Fee</span>
                <span className="font-medium text-zinc-900">
                  {cart.charges.delivery_fee === 0 ? (
                    <span className="text-emerald-600">FREE</span>
                  ) : (
                    `₹${cart.charges.delivery_fee}`
                  )}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Taxes ({Math.round(cart.charges.tax_rate * 100)}%)</span>
                <span className="font-medium text-zinc-900">₹{cart.charges.tax}</span>
              </div>
              <div className="flex justify-between border-t border-zinc-200 pt-2 text-sm font-bold text-zinc-900">
                <span>Total</span>
                <span>₹{cart.charges.total_amount}</span>
              </div>
            </div>

            {cart.charges.delivery_fee > 0 && (
              <p className="mt-2 text-[11px] text-emerald-700">
                Add ₹{cart.charges.free_delivery_threshold - cart.charges.subtotal} more for free delivery.
              </p>
            )}

            <button
              type="button"
              disabled={busy}
              onClick={onCheckout}
              className="mt-3 w-full rounded-xl bg-brand-500 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:opacity-50"
            >
              Review & Checkout • ₹{cart.charges.total_amount}
            </button>
          </div>
        </>
      )}
    </aside>
  );
}

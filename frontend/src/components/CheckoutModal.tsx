"use client";

import { useState } from "react";
import { AlertTriangle, Clock, MapPin, ShieldCheck, X } from "lucide-react";
import type { PrepareOrderResponse } from "@/lib/types";

export function CheckoutModal({
  preview,
  busy,
  onCancel,
  onConfirm,
}: {
  preview: PrepareOrderResponse;
  busy: boolean;
  onCancel: () => void;
  onConfirm: (highValueConfirmed: boolean) => void;
}) {
  const [highValueChecked, setHighValueChecked] = useState(false);

  const canConfirm = !preview.requires_high_value_confirm || highValueChecked;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-brand-500" />
            <h2 className="text-base font-bold text-zinc-900">Confirm Your Order</h2>
          </div>
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="scrollbar-thin flex-1 space-y-4 overflow-y-auto px-5 py-4 text-sm">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-zinc-400">
              Restaurant
            </p>
            <p className="font-semibold text-zinc-900">
              {preview.restaurant_name} ({preview.restaurant_id})
            </p>
          </div>

          <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-3 text-xs">
            <div className="flex items-start gap-2">
              <Clock className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
              <div>
                <p className="font-semibold text-zinc-900">
                  {preview.eta_minutes !== null
                    ? `Estimated Delivery: ~${preview.eta_minutes} mins`
                    : "Estimated Delivery: Not available"}
                </p>
                <p className="mt-0.5 text-zinc-600">{preview.eta_basis}</p>
              </div>
            </div>
            {preview.delivery_address_text && (
              <div className="mt-2 flex items-start gap-2 border-t border-zinc-200 pt-2">
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
                <p className="text-zinc-700">{preview.delivery_address_text}</p>
              </div>
            )}
          </div>

          {preview.allergen_warnings.length > 0 && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              <p className="mb-1 flex items-center gap-1.5 font-bold">
                <AlertTriangle className="h-4 w-4 text-rose-600" />
                Allergen Warnings
              </p>
              <ul className="list-disc space-y-1 pl-5">
                {preview.allergen_warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">
              Items ({preview.item_count})
            </p>
            <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
              {preview.items.map((item) => (
                <div
                  key={item.dish_id}
                  className="flex items-center justify-between px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-zinc-900">
                      {item.quantity} × {item.dish_name}
                    </span>
                    <span className="ml-1.5 font-mono text-[10px] text-zinc-400">
                      {item.dish_id}
                    </span>
                  </div>
                  <span className="font-semibold text-zinc-900">₹{item.line_total}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-1.5 rounded-xl bg-zinc-50 p-3 text-xs text-zinc-600">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span className="font-medium text-zinc-900">₹{preview.charges.subtotal}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery Fee</span>
              <span className="font-medium text-zinc-900">
                {preview.charges.delivery_fee === 0 ? "FREE" : `₹${preview.charges.delivery_fee}`}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Taxes</span>
              <span className="font-medium text-zinc-900">₹{preview.charges.tax}</span>
            </div>
            <div className="flex justify-between border-t border-zinc-200 pt-2 text-sm font-bold text-zinc-900">
              <span>Authoritative Total</span>
              <span>₹{preview.charges.total_amount}</span>
            </div>
          </div>

          {preview.requires_high_value_confirm && (
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
              <input
                type="checkbox"
                checked={highValueChecked}
                onChange={(e) => setHighValueChecked(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded accent-brand-500"
              />
              <span>
                <strong>High-value order confirmation:</strong> This order exceeds ₹
                {preview.high_value_threshold}. I explicitly confirm placing this ₹
                {preview.charges.total_amount} order.
              </span>
            </label>
          )}
        </div>

        <div className="flex gap-2.5 border-t border-zinc-200 px-5 py-3.5">
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="flex-1 rounded-xl border border-zinc-200 py-2.5 text-sm font-semibold text-zinc-700 hover:bg-zinc-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={busy || !canConfirm}
            onClick={() => onConfirm(highValueChecked)}
            className="flex-1 rounded-xl bg-brand-500 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Placing..." : `Place Order • ₹${preview.charges.total_amount}`}
          </button>
        </div>
      </div>
    </div>
  );
}

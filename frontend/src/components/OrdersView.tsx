"use client";

import { CheckCircle2, Clock, FastForward, PackageCheck, XCircle } from "lucide-react";
import type { Order, OrderStatus } from "@/lib/types";

const STEPS: { key: OrderStatus; label: string }[] = [
  { key: "confirmed", label: "Confirmed" },
  { key: "preparing", label: "Preparing" },
  { key: "out_for_delivery", label: "Out for delivery" },
  { key: "delivered", label: "Delivered" },
];

export function OrdersView({
  orders,
  latestOrderId,
  busy,
  onAdvance,
  onCancel,
  onRefresh,
}: {
  orders: Order[];
  latestOrderId: string | null;
  busy: boolean;
  onAdvance: (orderId: string) => void;
  onCancel: (orderId: string) => void;
  onRefresh: () => void;
}) {
  return (
    <div className="mx-auto max-w-4xl space-y-5 p-4 md:p-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-zinc-900">Your Orders & Tracking</h2>
          <p className="text-xs text-zinc-500">
            Live status simulation directly backed by the Twiggy Commerce API.
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="rounded-xl border border-zinc-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 hover:bg-zinc-50"
        >
          Refresh
        </button>
      </div>

      {orders.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-zinc-300 bg-white p-10 text-center">
          <PackageCheck className="mx-auto mb-2 h-8 w-8 text-zinc-300" />
          <p className="text-sm font-semibold text-zinc-700">No orders yet</p>
          <p className="mt-1 text-xs text-zinc-500">
            Place your first confirmed order via Genie Chat or Explore.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const isCancelled = order.status === "cancelled";
            const currentIdx = STEPS.findIndex((s) => s.key === order.status);
            const canAdvance = order.allowed_next_statuses.some((s) => s !== "cancelled");
            const canCancel = order.allowed_next_statuses.includes("cancelled");
            const isNew = order.id === latestOrderId;

            return (
              <div
                key={order.id}
                className={`rounded-2xl border bg-white p-5 shadow-sm ${
                  isNew ? "border-emerald-300 ring-2 ring-emerald-100" : "border-zinc-200"
                }`}
              >
                {isNew && (
                  <div className="mb-3 flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Order confirmed! Tracking updates appear below.
                  </div>
                )}

                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-mono text-xs font-bold text-brand-600">{order.id}</p>
                    <h3 className="text-base font-bold text-zinc-900">
                      {order.restaurant_name || order.restaurant_id}
                    </h3>
                    <p className="text-xs text-zinc-500">
                      {new Date(order.created_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold text-zinc-900">₹{order.total_amount}</p>
                    <span
                      className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
                        isCancelled
                          ? "bg-rose-100 text-rose-700"
                          : order.status === "delivered"
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-brand-100 text-brand-700"
                      }`}
                    >
                      {order.status.replaceAll("_", " ")}
                    </span>
                  </div>
                </div>

                {/* Progress Timeline */}
                {isCancelled ? (
                  <div className="mt-4 flex items-center gap-2 rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
                    <XCircle className="h-4 w-4" />
                    This order was cancelled before preparation started.
                  </div>
                ) : (
                  <div className="mt-4 grid grid-cols-4 gap-2">
                    {STEPS.map((step, idx) => {
                      const done = idx <= currentIdx;
                      return (
                        <div key={step.key} className="space-y-1.5">
                          <div
                            className={`h-2 rounded-full transition-colors ${
                              done ? "bg-brand-500" : "bg-zinc-200"
                            }`}
                          />
                          <p
                            className={`text-[11px] font-semibold ${
                              done ? "text-zinc-900" : "text-zinc-400"
                            }`}
                          >
                            {step.label}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                )}

                {order.eta_minutes !== null && !isCancelled && order.status !== "delivered" && (
                  <p className="mt-3 inline-flex items-center gap-1.5 text-xs text-zinc-600">
                    <Clock className="h-3.5 w-3.5 text-brand-500" />
                    Estimated delivery: <strong>~{order.eta_minutes} mins</strong>
                  </p>
                )}

                <div className="mt-4 divide-y divide-zinc-100 rounded-xl border border-zinc-100 bg-zinc-50/70">
                  {order.items.map((item) => (
                    <div
                      key={`${order.id}-${item.dish_id}`}
                      className="flex justify-between px-3 py-2 text-xs"
                    >
                      <span>
                        <strong>{item.quantity}×</strong> {item.dish_name}{" "}
                        <span className="font-mono text-[10px] text-zinc-400">
                          ({item.dish_id})
                        </span>
                      </span>
                      <span className="font-medium text-zinc-800">₹{item.line_total}</span>
                    </div>
                  ))}
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-500">
                  <span>
                    Subtotal ₹{order.subtotal} • Delivery ₹{order.delivery_fee} • Tax ₹
                    {order.tax}
                  </span>
                  <div className="flex gap-2">
                    {canCancel && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onCancel(order.id)}
                        className="rounded-xl border border-rose-200 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                      >
                        Cancel Order
                      </button>
                    )}
                    {canAdvance && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onAdvance(order.id)}
                        className="inline-flex items-center gap-1 rounded-xl bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
                      >
                        <FastForward className="h-3.5 w-3.5" />
                        Simulate Next Status
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

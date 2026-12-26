"use client";

import { useState } from "react";
import { KeyRound, MapPin, Plus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Address, DietType, UserProfile } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];

export function ProfileModal({
  token,
  user,
  addresses,
  onUserUpdated,
  onAddressesChanged,
  onClose,
}: {
  token: string;
  user: UserProfile;
  addresses: Address[];
  onUserUpdated: (user: UserProfile) => void;
  onAddressesChanged: () => void;
  onClose: () => void;
}) {
  const [city, setCity] = useState(user.city || "Bengaluru");
  const [diet, setDiet] = useState<DietType>(user.diet || "veg");
  const [allergens, setAllergens] = useState<string[]>(user.allergens || []);
  const [addrText, setAddrText] = useState("");
  const [addrLat, setAddrLat] = useState("");
  const [addrLng, setAddrLng] = useState("");
  const [mcpToken, setMcpToken] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const toggleAllergen = (a: string) =>
    setAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );

  async function saveProfile() {
    setErr(null);
    setMsg(null);
    try {
      const updated = await api.updateProfile(token, { city, diet, allergens });
      onUserUpdated(updated);
      setMsg("Profile preferences saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update profile.");
    }
  }

  async function addAddress(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      await api.createAddress(token, {
        label: "Delivery",
        address_text: addrText,
        city,
        lat: addrLat ? Number(addrLat) : null,
        lng: addrLng ? Number(addrLng) : null,
        is_default: true,
      });
      setAddrText("");
      setAddrLat("");
      setAddrLng("");
      onAddressesChanged();
      setMsg("Address saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save address.");
    }
  }

  async function issueMcpToken() {
    setErr(null);
    try {
      const created = await api.createPersonalToken(token, "external-mcp-client");
      setMcpToken(created.token);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to create MCP token.");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-3.5">
          <h2 className="text-base font-bold text-zinc-900">Preferences, Addresses & MCP Token</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="scrollbar-thin flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
          {msg && <div className="rounded-xl bg-emerald-50 px-3 py-2 text-emerald-700">{msg}</div>}
          {err && <div className="rounded-xl bg-rose-50 px-3 py-2 text-rose-700">{err}</div>}

          <section className="space-y-2.5">
            <h3 className="font-bold text-zinc-800">Dietary & Allergen Profile</h3>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="rounded-xl border border-zinc-200 px-3 py-2 outline-none focus:border-brand-500"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <select
                value={diet}
                onChange={(e) => setDiet(e.target.value as DietType)}
                className="rounded-xl border border-zinc-200 px-3 py-2 outline-none focus:border-brand-500"
              >
                <option value="veg">Vegetarian</option>
                <option value="jain">Jain</option>
                <option value="egg">Eggetarian</option>
                <option value="nonveg">Non-Vegetarian</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {ALLERGENS.map((a) => (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full px-2.5 py-1 font-medium transition ${
                    allergens.includes(a)
                      ? "bg-rose-600 text-white"
                      : "bg-zinc-100 text-zinc-600"
                  }`}
                >
                  {a.replace("_", " ")}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={saveProfile}
              className="rounded-xl bg-zinc-900 px-3.5 py-1.5 font-semibold text-white hover:bg-zinc-800"
            >
              Save Preferences
            </button>
          </section>

          <section className="space-y-2.5 border-t border-zinc-200 pt-4">
            <h3 className="flex items-center gap-1.5 font-bold text-zinc-800">
              <MapPin className="h-3.5 w-3.5 text-brand-500" />
              Delivery Addresses (Coordinates enable real ETA)
            </h3>
            {addresses.map((addr) => (
              <div
                key={addr.id}
                className="flex items-center justify-between rounded-xl border border-zinc-200 px-3 py-2"
              >
                <div>
                  <p className="font-semibold text-zinc-900">{addr.address_text}</p>
                  <p className="text-[10px] text-zinc-500">
                    {addr.city}
                    {addr.lat !== null && addr.lng !== null
                      ? ` • (${addr.lat}, ${addr.lng})`
                      : " • No coordinates (ETA unavailable)"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteAddress(token, addr.id);
                    onAddressesChanged();
                  }}
                  className="rounded p-1 text-zinc-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
            <form onSubmit={addAddress} className="space-y-2">
              <input
                required
                placeholder="Street address (e.g. Indiranagar, Bengaluru)"
                value={addrText}
                onChange={(e) => setAddrText(e.target.value)}
                className="w-full rounded-xl border border-zinc-200 px-3 py-2 outline-none focus:border-brand-500"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  step="any"
                  placeholder="Lat (optional, e.g. 12.9784)"
                  value={addrLat}
                  onChange={(e) => setAddrLat(e.target.value)}
                  className="rounded-xl border border-zinc-200 px-3 py-2 outline-none focus:border-brand-500"
                />
                <input
                  type="number"
                  step="any"
                  placeholder="Lng (optional, e.g. 77.6408)"
                  value={addrLng}
                  onChange={(e) => setAddrLng(e.target.value)}
                  className="rounded-xl border border-zinc-200 px-3 py-2 outline-none focus:border-brand-500"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded-xl border border-zinc-300 px-3 py-1.5 font-semibold text-zinc-800 hover:bg-zinc-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Address
              </button>
            </form>
          </section>

          <section className="space-y-2.5 border-t border-zinc-200 pt-4">
            <h3 className="flex items-center gap-1.5 font-bold text-zinc-800">
              <KeyRound className="h-3.5 w-3.5 text-brand-500" />
              External MCP Client Token
            </h3>
            <p className="text-zinc-500">
              Generate a revocable Bearer token to connect external AI assistants to{" "}
              <code className="rounded bg-zinc-100 px-1 py-0.5 font-mono">
                http://127.0.0.1:8001/mcp
              </code>
              .
            </p>
            <button
              type="button"
              onClick={issueMcpToken}
              className="rounded-xl bg-brand-500 px-3.5 py-1.5 font-semibold text-white hover:bg-brand-600"
            >
              Generate Personal MCP Token
            </button>
            {mcpToken && (
              <div className="rounded-xl bg-zinc-900 p-3 font-mono text-[11px] text-emerald-300 break-all">
                {mcpToken}
                <p className="mt-1 font-sans text-[10px] text-zinc-400">
                  Shown only once — copy this into your MCP client Authorization header.
                </p>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { Dish, Restaurant } from "@/lib/types";
import { DishCard, RestaurantCard } from "./RecommendationCards";

const CITIES = ["", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];

export function ExploreView({
  defaultCity,
  userAllergens,
  busy,
  onAddDish,
}: {
  defaultCity: string;
  userAllergens: string[];
  busy: boolean;
  onAddDish: (dish: Dish) => void;
}) {
  const [mode, setMode] = useState<"restaurants" | "dishes">("restaurants");
  const [query, setQuery] = useState("");
  const [city, setCity] = useState(defaultCity);
  const [vegType, setVegType] = useState("");
  const [jainOnly, setJainOnly] = useState(false);
  const [openOnly, setOpenOnly] = useState(true);
  const [maxPrice, setMaxPrice] = useState("");
  const [excluded, setExcluded] = useState<string[]>(userAllergens);

  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menuDishes, setMenuDishes] = useState<Dish[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setExcluded(userAllergens);
  }, [userAllergens]);

  async function runSearch() {
    setLoading(true);
    setError(null);
    setSelectedRest(null);
    try {
      if (mode === "restaurants") {
        const res = await api.listRestaurants({
          q: query || undefined,
          city: city || undefined,
          open_only: openOnly,
          limit: 40,
        });
        setRestaurants(res.items);
      } else {
        const res = await api.searchDishes({
          q: query || undefined,
          city: city || undefined,
          veg_type: vegType || undefined,
          jain_friendly: jainOnly ? true : undefined,
          exclude_allergens: excluded.length ? excluded.join(",") : undefined,
          max_price: maxPrice ? Number(maxPrice) : undefined,
          open_only: openOnly,
          limit: 40,
        });
        setDishes(res.items);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load catalog.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runSearch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, city, openOnly, jainOnly, vegType]);

  async function openMenu(restaurant: Restaurant) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMenu(restaurant.id);
      setSelectedRest(res.restaurant);
      setMenuDishes(res.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load menu.");
    } finally {
      setLoading(false);
    }
  }

  const toggleAllergen = (a: string) =>
    setExcluded((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );

  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 md:p-6">
      {selectedRest ? (
        <>
          <button
            type="button"
            onClick={() => setSelectedRest(null)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-zinc-600 hover:text-brand-600"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to restaurants
          </button>
          <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xl font-bold text-zinc-900">{selectedRest.name}</h2>
                <p className="text-xs text-zinc-500">
                  {selectedRest.cuisine} • {selectedRest.city} • {selectedRest.open_hours}
                </p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold ${
                  selectedRest.is_open
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-rose-50 text-rose-700"
                }`}
              >
                {selectedRest.is_open ? "Open for orders" : "Currently closed"}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {menuDishes.map((dish) => (
              <DishCard
                key={dish.id}
                dish={{
                  ...dish,
                  restaurant_name: selectedRest.name,
                  restaurant_is_open: selectedRest.is_open,
                }}
                userAllergens={userAllergens}
                onAdd={onAddDish}
                busy={busy}
              />
            ))}
          </div>
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-zinc-900">Explore Restaurants & Dishes</h2>
              <p className="text-xs text-zinc-500">
                Live data from 120 restaurants & 3,000 dishes in SQLite.
              </p>
            </div>
            <div className="flex rounded-xl bg-zinc-200/70 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setMode("restaurants")}
                className={`rounded-lg px-3 py-1.5 transition ${
                  mode === "restaurants" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
                }`}
              >
                Restaurants
              </button>
              <button
                type="button"
                onClick={() => setMode("dishes")}
                className={`rounded-lg px-3 py-1.5 transition ${
                  mode === "dishes" ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600"
                }`}
              >
                Dishes
              </button>
            </div>
          </div>

          <div className="space-y-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
            <div className="flex flex-wrap gap-2">
              <div className="relative min-w-[200px] flex-1">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && runSearch()}
                  placeholder={
                    mode === "restaurants"
                      ? "Search restaurant or cuisine..."
                      : "Search dish name (e.g. biryani, dosa)..."
                  }
                  className="w-full rounded-xl border border-zinc-200 py-2 pl-9 pr-3 text-xs outline-none focus:border-brand-500"
                />
              </div>

              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="rounded-xl border border-zinc-200 px-3 py-2 text-xs outline-none focus:border-brand-500"
              >
                {CITIES.map((c) => (
                  <option key={c || "all"} value={c}>
                    {c || "All cities"}
                  </option>
                ))}
              </select>

              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-zinc-200 px-3 py-2 text-xs font-medium text-zinc-700">
                <input
                  type="checkbox"
                  checked={openOnly}
                  onChange={(e) => setOpenOnly(e.target.checked)}
                  className="accent-brand-500"
                />
                Open only
              </label>

              <button
                type="button"
                onClick={runSearch}
                className="rounded-xl bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
              >
                Search
              </button>
            </div>

            {mode === "dishes" && (
              <div className="flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-3 text-xs">
                <select
                  value={vegType}
                  onChange={(e) => setVegType(e.target.value)}
                  className="rounded-lg border border-zinc-200 px-2.5 py-1.5"
                >
                  <option value="">All diets</option>
                  <option value="veg">Veg only</option>
                  <option value="egg">Egg</option>
                  <option value="nonveg">Non-veg</option>
                </select>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-zinc-200 px-2.5 py-1.5 font-medium">
                  <input
                    type="checkbox"
                    checked={jainOnly}
                    onChange={(e) => setJainOnly(e.target.checked)}
                    className="accent-emerald-600"
                  />
                  Jain friendly
                </label>
                <input
                  type="number"
                  min={0}
                  placeholder="Max ₹"
                  value={maxPrice}
                  onChange={(e) => setMaxPrice(e.target.value)}
                  className="w-24 rounded-lg border border-zinc-200 px-2.5 py-1.5"
                />
                <span className="ml-1 text-[11px] font-medium text-zinc-500">Exclude:</span>
                {ALLERGENS.map((a) => (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium transition ${
                      excluded.includes(a)
                        ? "bg-rose-600 text-white"
                        : "bg-zinc-100 text-zinc-600"
                    }`}
                  >
                    {a.replace("_", " ")}
                  </button>
                ))}
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="py-12 text-center text-sm text-zinc-500">Loading...</div>
          ) : mode === "restaurants" ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {restaurants.map((r) => (
                <RestaurantCard key={r.id} restaurant={r} onViewMenu={openMenu} />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {dishes.map((d) => (
                <DishCard
                  key={d.id}
                  dish={d}
                  userAllergens={userAllergens}
                  onAdd={onAddDish}
                  busy={busy}
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

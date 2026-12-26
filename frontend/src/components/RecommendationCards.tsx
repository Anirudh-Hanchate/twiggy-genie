"use client";

import { Clock, MapPin, Plus, Star } from "lucide-react";
import type { Dish, Restaurant } from "@/lib/types";
import { AllergenBadges, JainBadge, SpiceBadge, VegBadge } from "./Badges";

export function RestaurantCard({
  restaurant,
  onViewMenu,
}: {
  restaurant: Restaurant;
  onViewMenu: (restaurant: Restaurant) => void;
}) {
  return (
    <div className="flex flex-col justify-between rounded-2xl border border-zinc-200 bg-white p-3.5 shadow-sm transition hover:border-brand-200 hover:shadow-md">
      <div>
        <div className="mb-1.5 flex items-start justify-between gap-2">
          <div>
            <h4 className="font-semibold text-zinc-900">{restaurant.name}</h4>
            <p className="text-xs text-zinc-500">
              {restaurant.cuisine} •{" "}
              <span className="inline-flex items-center gap-0.5">
                <MapPin className="h-3 w-3" />
                {restaurant.city}
              </span>
            </p>
          </div>
          {restaurant.rating !== null && (
            <span className="inline-flex shrink-0 items-center gap-0.5 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
              <Star className="h-3 w-3 fill-emerald-600 text-emerald-600" />
              {restaurant.rating.toFixed(1)}
            </span>
          )}
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
          <span
            className={`rounded-full px-2 py-0.5 font-medium ${
              restaurant.is_open
                ? "bg-emerald-50 text-emerald-700"
                : "bg-rose-50 text-rose-700"
            }`}
          >
            {restaurant.is_open ? "Open" : "Closed"}
          </span>
          {restaurant.open_hours && (
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-zinc-600">
              {restaurant.open_hours}
            </span>
          )}
          <span className="rounded-full bg-zinc-100 px-2 py-0.5 font-mono text-zinc-500">
            {restaurant.id}
          </span>
        </div>
      </div>

      <button
        type="button"
        onClick={() => onViewMenu(restaurant)}
        className="mt-3 w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-xs font-semibold text-zinc-800 transition hover:border-brand-500 hover:bg-brand-50 hover:text-brand-700"
      >
        View Menu
      </button>
    </div>
  );
}

export function DishCard({
  dish,
  userAllergens = [],
  onAdd,
  busy = false,
}: {
  dish: Dish;
  userAllergens?: string[];
  onAdd: (dish: Dish) => void;
  busy?: boolean;
}) {
  const closed = dish.restaurant_is_open === false;
  return (
    <div className="flex flex-col justify-between rounded-2xl border border-zinc-200 bg-white p-3.5 shadow-sm transition hover:border-brand-200 hover:shadow-md">
      <div>
        <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
          <VegBadge vegType={dish.veg_type} />
          {dish.jain_friendly && <JainBadge />}
          <SpiceBadge level={dish.spice_level} />
          <span className="ml-auto font-mono text-[10px] text-zinc-400">
            {dish.id}
          </span>
        </div>

        <h4 className="font-semibold text-zinc-900">{dish.name}</h4>
        {dish.restaurant_name && (
          <p className="text-xs text-zinc-500">
            {dish.restaurant_name}
            {closed && (
              <span className="ml-1.5 rounded bg-rose-50 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                Closed
              </span>
            )}
          </p>
        )}

        <div className="mt-2">
          <AllergenBadges
            known={dish.allergen_info_known}
            allergens={dish.allergens}
            userAllergens={userAllergens}
          />
        </div>
      </div>

      <div className="mt-3 flex items-center justify-between gap-2 border-t border-zinc-100 pt-2.5">
        <div>
          <span className="text-base font-bold text-zinc-900">₹{dish.price}</span>
          {dish.prep_minutes !== null && (
            <span className="ml-2 inline-flex items-center gap-0.5 text-[11px] text-zinc-500">
              <Clock className="h-3 w-3" />
              {dish.prep_minutes}m prep
            </span>
          )}
        </div>

        <button
          type="button"
          disabled={busy || closed}
          onClick={() => onAdd(dish)}
          className="inline-flex items-center gap-1 rounded-xl bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:bg-zinc-200 disabled:text-zinc-500"
        >
          <Plus className="h-3.5 w-3.5" />
          {closed ? "Closed" : "Add"}
        </button>
      </div>
    </div>
  );
}

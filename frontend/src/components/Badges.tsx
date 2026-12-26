"use client";

import { AlertTriangle, Flame, Leaf } from "lucide-react";
import type { VegType } from "@/lib/types";

export function VegBadge({ vegType }: { vegType: VegType }) {
  const color =
    vegType === "veg"
      ? "border-emerald-600 text-emerald-700"
      : vegType === "egg"
      ? "border-amber-500 text-amber-600"
      : "border-rose-600 text-rose-700";
  const dot =
    vegType === "veg"
      ? "bg-emerald-600"
      : vegType === "egg"
      ? "bg-amber-500"
      : "bg-rose-600";

  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${color}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {vegType === "nonveg" ? "Non-veg" : vegType}
    </span>
  );
}

export function JainBadge() {
  return (
    <span className="inline-flex items-center gap-0.5 rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
      <Leaf className="h-2.5 w-2.5" />
      Jain
    </span>
  );
}

export function SpiceBadge({ level }: { level: number | null }) {
  if (level === null || level === undefined) return null;
  if (level === 0) {
    return (
      <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium text-zinc-600">
        No spice
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-0.5 rounded bg-orange-50 px-1.5 py-0.5 text-[10px] font-medium text-orange-700">
      <Flame className="h-2.5 w-2.5" />
      {level}/5
    </span>
  );
}

export function AllergenBadges({
  known,
  allergens,
  userAllergens = [],
}: {
  known: boolean;
  allergens: string[] | null;
  userAllergens?: string[];
}) {
  if (!known || allergens === null) {
    return (
      <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
        <AlertTriangle className="h-2.5 w-2.5" />
        Allergens unknown
      </span>
    );
  }

  if (allergens.length === 0) {
    return (
      <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium text-zinc-500">
        None declared
      </span>
    );
  }

  const userSet = new Set(userAllergens.map((a) => a.toLowerCase()));
  return (
    <div className="flex flex-wrap gap-1">
      {allergens.map((a) => {
        const isConflict = userSet.has(a.toLowerCase());
        return (
          <span
            key={a}
            className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-medium ${
              isConflict
                ? "bg-rose-100 text-rose-700 ring-1 ring-rose-300"
                : "bg-zinc-100 text-zinc-600"
            }`}
          >
            {isConflict && <AlertTriangle className="h-2.5 w-2.5" />}
            {a.replace("_", " ")}
          </span>
        );
      })}
    </div>
  );
}

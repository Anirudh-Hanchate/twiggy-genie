"""Deterministic natural-language constraint extractor for Twiggy Genie.

Parses user messages and profile preferences into structured constraints so the
LLM orchestration layer enforces dietary rules, allergens, budgets, and delivery
limits consistently and asks clarifying questions when requests are too vague.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

KNOWN_CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
KNOWN_ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")

ALLERGEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "dairy": ("dairy", "milk", "cheese", "lactose", "paneer", "ghee", "butter"),
    "egg": ("egg", "eggs"),
    "gluten": ("gluten", "wheat"),
    "peanut": ("peanut", "peanuts", "groundnut", "groundnuts"),
    "shellfish": ("shellfish", "prawn", "prawns", "shrimp", "crab", "lobster"),
    "soy": ("soy", "soya", "soybean", "tofu"),
    "tree_nut": ("tree_nut", "tree nut", "tree nuts", "almond", "cashew", "walnut", "pistachio"),
}

VAGUE_PATTERNS = (
    r"^something\s+nice[.!?]*$",
    r"^anything[.!?]*$",
    r"^surprise\s+me[.!?]*$",
    r"^food[.!?]*$",
    r"^order\s+food[.!?]*$",
    r"^make\s+it\s+(two|2|three|3)[.!?]*$",
    r"^same\s+again[.!?]*$",
)


@dataclass
class ParsedConstraints:
    diet: str | None = None
    jain_friendly: bool | None = None
    exclude_allergens: list[str] = field(default_factory=list)
    max_total_budget: int | None = None
    max_delivery_minutes: int | None = None
    city: str | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    requested_quantity: int | None = None
    needs_clarification: bool = False
    clarification_reason: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _detect_allergens_from_text(lower: str) -> list[str]:
    found: list[str] = []
    negation_patterns = (
        r"(?:no|without|avoid|allergic to|allergy to|free of|minus)\s+([a-z_ ]{2,25})",
        r"([a-z_]+)[-\s]free",
    )
    candidate_spans: list[str] = []
    for pat in negation_patterns:
        for m in re.finditer(pat, lower):
            candidate_spans.append(m.group(1))

    for span in candidate_spans:
        for code, terms in ALLERGEN_SYNONYMS.items():
            if any(re.search(rf"\b{re.escape(t)}\b", span) for t in terms):
                if code not in found:
                    found.append(code)
    return found


def parse_constraints(
    message: str,
    *,
    profile: dict[str, Any] | None = None,
    has_history: bool = False,
) -> ParsedConstraints:
    """Extract structured food-ordering constraints from a natural-language message."""
    prof = profile or {}
    text = message.strip()
    lower = text.lower()
    constraints = ParsedConstraints()

    # 1. City
    for city in KNOWN_CITIES:
        if re.search(rf"\b{re.escape(city.lower())}\b", lower):
            constraints.city = city
            break
    if constraints.city is None and prof.get("city"):
        constraints.city = prof["city"]

    # 2. Diet / veg_type / Jain
    if re.search(r"\bjain\b", lower):
        constraints.diet = "jain"
        constraints.jain_friendly = True
    elif re.search(r"\b(?:non[-\s]?veg|chicken|mutton|fish|prawn|seafood)\b", lower):
        constraints.diet = "nonveg"
    elif re.search(r"\b(?:vegetarian|veg)\b", lower):
        constraints.diet = "veg"
    elif prof.get("diet"):
        constraints.diet = prof["diet"]
        if prof["diet"] == "jain":
            constraints.jain_friendly = True

    # 3. Allergens (merge profile allergens + explicitly mentioned exclusions)
    merged_allergens: list[str] = []
    for raw in prof.get("allergens") or []:
        code = str(raw).strip().lower()
        if code and code not in merged_allergens:
            merged_allergens.append(code)
    for code in _detect_allergens_from_text(lower):
        if code not in merged_allergens:
            merged_allergens.append(code)
    constraints.exclude_allergens = merged_allergens

    # 4. Budget constraint
    budget_match = re.search(
        r"(?:under|below|max|within|less than|<=?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})",
        lower,
    )
    if budget_match:
        constraints.max_total_budget = int(budget_match.group(1))
    elif prof.get("budget") is not None:
        constraints.max_total_budget = int(prof["budget"])
        constraints.notes.append(f"Using profile budget limit of INR {constraints.max_total_budget}.")

    # 5. Delivery-time constraint
    eta_match = re.search(
        r"(?:in|within|under|less than)\s*(\d{1,3})\s*(?:min|mins|minute|minutes)",
        lower,
    )
    if eta_match:
        constraints.max_delivery_minutes = int(eta_match.group(1))
        constraints.notes.append(
            "Verify delivery time strictly against actual prep_minutes and coordinate-based ETA; never fabricate travel time."
        )

    # 6. Spice preference
    if re.search(r"\b(?:extra spicy|very spicy|hot)\b", lower):
        constraints.min_spice = 4
    elif re.search(r"\bspicy\b", lower):
        constraints.min_spice = 3
    elif re.search(r"\b(?:mild|light|no spice|not spicy)\b", lower):
        constraints.max_spice = 2

    # 7. Quantity hint
    qty_match = re.search(r"\b(?:order|get|add)\s+(\d{1,2})\b", lower)
    if qty_match:
        constraints.requested_quantity = int(qty_match.group(1))
    elif re.search(r"\bfor two\b|\bmake it two\b", lower):
        constraints.requested_quantity = 2

    # 8. Vague request / missing context detection
    for pat in VAGUE_PATTERNS:
        if re.match(pat, lower):
            if "make it" in lower or "same again" in lower:
                if not has_history:
                    constraints.needs_clarification = True
                    constraints.clarification_reason = (
                        "Reference to an earlier item without conversation history."
                    )
            else:
                constraints.needs_clarification = True
                constraints.clarification_reason = (
                    "Request does not specify cuisine, dish type, dietary/spice preference, or budget."
                )
            break

    return constraints

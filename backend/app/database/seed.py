"""Idempotent database seeding for default categories, aliases, and app settings."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.types import normalize_text
from app.models.category import Category, CategoryAlias
from app.models.settings import AppSettings


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "category"


DEFAULT_CATEGORIES: list[dict[str, object]] = [
    # --- Expenses (16) ---
    {
        "group_type": "expense",
        "name": "Groceries",
        "icon": "shopping-cart",
        "color": "#10b981",
        "aliases": ["milk", "vegetables", "veggies", "fruits", "kirana", "supermarket", "bigbasket", "blinkit"],
    },
    {
        "group_type": "expense",
        "name": "Household",
        "icon": "home",
        "color": "#14b8a6",
        "aliases": ["cleaning", "detergent", "maintenance", "maid", "repairs", "gas cylinder", "lpg"],
    },
    {
        "group_type": "expense",
        "name": "Electricity",
        "icon": "zap",
        "color": "#f59e0b",
        "aliases": ["electricity bill", "power bill", "eb bill", "bescom", "tata power"],
    },
    {
        "group_type": "expense",
        "name": "Water",
        "icon": "droplets",
        "color": "#0ea5e9",
        "aliases": ["water bill", "water can", "drinking water"],
    },
    {
        "group_type": "expense",
        "name": "Rent",
        "icon": "building-2",
        "color": "#8b5cf6",
        "aliases": ["house rent", "flat rent", "apartment rent"],
    },
    {
        "group_type": "expense",
        "name": "Internet",
        "icon": "wifi",
        "color": "#3b82f6",
        "aliases": ["wifi", "broadband", "fiber", "jiofiber", "airtel xstream", "mobile recharge", "recharge"],
    },
    {
        "group_type": "expense",
        "name": "Transportation",
        "icon": "car",
        "color": "#6366f1",
        "aliases": ["cab", "auto", "uber", "ola", "rapido", "metro", "bus", "train", "toll", "parking"],
    },
    {
        "group_type": "expense",
        "name": "Petrol",
        "icon": "fuel",
        "color": "#f97316",
        "aliases": ["fuel", "diesel", "petrol bunk", "cng"],
    },
    {
        "group_type": "expense",
        "name": "Food",
        "icon": "utensils",
        "color": "#ef4444",
        "aliases": ["dining", "restaurant", "swiggy", "zomato", "lunch", "dinner", "breakfast", "coffee", "tea", "snacks"],
    },
    {
        "group_type": "expense",
        "name": "Shopping",
        "icon": "shopping-bag",
        "color": "#ec4899",
        "aliases": ["amazon", "flipkart", "myntra", "clothes", "electronics", "shoes"],
    },
    {
        "group_type": "expense",
        "name": "Medical",
        "icon": "heart-pulse",
        "color": "#dc2626",
        "aliases": ["hospital", "doctor", "pharmacy", "medicine", "medicines", "health", "lab test"],
    },
    {
        "group_type": "expense",
        "name": "Child expenses",
        "icon": "baby",
        "color": "#a855f7",
        "aliases": ["school", "tuition", "kids", "toys", "diapers", "child"],
    },
    {
        "group_type": "expense",
        "name": "Entertainment",
        "icon": "clapperboard",
        "color": "#f43f5e",
        "aliases": ["movie", "movies", "outing", "travel", "games", "concert"],
    },
    {
        "group_type": "expense",
        "name": "Subscriptions",
        "icon": "repeat",
        "color": "#06b6d4",
        "aliases": ["netflix", "prime", "hotstar", "spotify", "youtube premium", "icloud", "membership"],
    },
    {
        "group_type": "expense",
        "name": "Education",
        "icon": "graduation-cap",
        "color": "#2563eb",
        "aliases": ["course", "books", "udemy", "exam", "college", "training"],
    },
    {
        "group_type": "expense",
        "name": "Other",
        "icon": "ellipsis",
        "color": "#64748b",
        "aliases": ["misc", "miscellaneous"],
    },
    # --- Income (7) ---
    {
        "group_type": "income",
        "name": "Salary",
        "icon": "briefcase",
        "color": "#10b981",
        "aliases": ["monthly salary", "paycheck", "stipend", "wages"],
    },
    {
        "group_type": "income",
        "name": "Bonus",
        "icon": "gift",
        "color": "#22c55e",
        "aliases": ["performance bonus", "incentive", "variable pay"],
    },
    {
        "group_type": "income",
        "name": "Business",
        "icon": "store",
        "color": "#0ea5e9",
        "aliases": ["business income", "sales", "profit"],
    },
    {
        "group_type": "income",
        "name": "Freelancing",
        "icon": "laptop",
        "color": "#6366f1",
        "aliases": ["freelance", "consulting", "gig", "contract"],
    },
    {
        "group_type": "income",
        "name": "Interest",
        "icon": "percent",
        "color": "#14b8a6",
        "aliases": ["bank interest", "fd interest", "savings interest", "dividend"],
    },
    {
        "group_type": "income",
        "name": "Rental income",
        "icon": "key-round",
        "color": "#8b5cf6",
        "aliases": ["rent received", "tenant rent"],
    },
    {
        "group_type": "income",
        "name": "Other",
        "icon": "ellipsis",
        "color": "#64748b",
        "aliases": ["cashback", "gift received", "misc income"],
    },
    # --- Investments (8) ---
    {
        "group_type": "investment",
        "name": "Mutual funds",
        "icon": "pie-chart",
        "color": "#0ea5e9",
        "aliases": ["mf", "mutual fund", "index fund", "elss"],
    },
    {
        "group_type": "investment",
        "name": "SIP",
        "icon": "trending-up",
        "color": "#10b981",
        "aliases": ["sip contribution", "monthly sip"],
    },
    {
        "group_type": "investment",
        "name": "Stocks",
        "icon": "candlestick-chart",
        "color": "#6366f1",
        "aliases": ["equity", "shares", "stock", "nse", "bse", "etf"],
    },
    {
        "group_type": "investment",
        "name": "EPF/PF",
        "icon": "landmark",
        "color": "#0f766e",
        "aliases": ["epf", "pf", "provident fund", "vpf"],
    },
    {
        "group_type": "investment",
        "name": "PPF",
        "icon": "shield-check",
        "color": "#0891b2",
        "aliases": ["public provident fund"],
    },
    {
        "group_type": "investment",
        "name": "Fixed deposits",
        "icon": "vault",
        "color": "#f59e0b",
        "aliases": ["fd", "fixed deposit", "rd", "recurring deposit", "term deposit"],
    },
    {
        "group_type": "investment",
        "name": "Gold",
        "icon": "coins",
        "color": "#eab308",
        "aliases": ["sgb", "gold etf", "sovereign gold bond", "digital gold"],
    },
    {
        "group_type": "investment",
        "name": "Other",
        "icon": "layers",
        "color": "#64748b",
        "aliases": ["nps", "bonds", "debentures", "other investment"],
    },
]


def seed_defaults(db: Session, user_id: str | None = None) -> dict[str, int]:
    """Ensure per-user AppSettings and default INR categories/aliases exist.

    Safe to call repeatedly; existing user customizations are preserved.
    """
    settings = get_settings()
    created_categories = 0
    created_aliases = 0

    existing_app_settings = db.execute(
        select(AppSettings).where(AppSettings.user_id == user_id)
    ).scalar_one_or_none()
    if existing_app_settings is None:
        db.add(
            AppSettings(
                user_id=user_id,
                currency_code=settings.default_currency,
                currency_symbol=settings.default_currency_symbol,
                timezone=settings.default_timezone,
                theme="system",
                session_idle_minutes=settings.session_idle_minutes,
                session_max_hours=settings.session_max_hours,
                remote_session_idle_minutes=settings.remote_session_idle_minutes,
            )
        )

    sort_counters: dict[str, int] = {"expense": 0, "income": 0, "investment": 0}
    for item in DEFAULT_CATEGORIES:
        group_type = str(item["group_type"])
        name = str(item["name"])
        norm_name = normalize_text(name)
        sort_order = sort_counters[group_type]
        sort_counters[group_type] += 1

        category = db.execute(
            select(Category).where(
                Category.user_id == user_id,
                Category.group_type == group_type,
                Category.normalized_name == norm_name,
            )
        ).scalar_one_or_none()

        if category is None:
            category = Category(
                user_id=user_id,
                group_type=group_type,
                name=name,
                normalized_name=norm_name,
                slug=_slugify(f"{group_type}-{name}"),
                icon=str(item["icon"]),
                color=str(item["color"]),
                sort_order=sort_order,
                is_active=True,
                is_archived=False,
                is_system=True,
            )
            db.add(category)
            db.flush()
            created_categories += 1

            for alias_raw in item["aliases"]:  # type: ignore[union-attr]
                alias = str(alias_raw).strip()
                norm_alias = normalize_text(alias)
                if not norm_alias:
                    continue
                db.add(
                    CategoryAlias(
                        category_id=category.id,
                        alias=alias,
                        normalized_alias=norm_alias,
                    )
                )
                created_aliases += 1

    db.commit()
    return {
        "created_categories": created_categories,
        "created_aliases": created_aliases,
    }

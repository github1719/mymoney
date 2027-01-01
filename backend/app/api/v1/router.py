"""Aggregate router for /api/v1 endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    accounts,
    auth,
    backups,
    budgets,
    categories,
    dashboard,
    health,
    investments,
    net_worth,
    recurring,
    reports,
    settings,
    transactions,
    voice,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(categories.router)
api_router.include_router(accounts.router)
api_router.include_router(transactions.router)
api_router.include_router(investments.router)
api_router.include_router(budgets.router)
api_router.include_router(reports.router)
api_router.include_router(net_worth.router)
api_router.include_router(recurring.router)
api_router.include_router(backups.router)
api_router.include_router(settings.router)
api_router.include_router(voice.router)

"""Deterministic account balance calculation engine (shared across Dashboard, Accounts, Net Worth).

Rules:
- For normal asset accounts (cash, savings, bank, upi, other):
    balance = opening_balance_paise
              + income
              + refund / reimbursement
              + incoming transfers (to_account_id == account.id)
              - expenses
              - investments (funded from this account)
              - outgoing transfers (account_id == account.id)
- For credit_card accounts (liability tracking — positive balance = outstanding owed!):
    outstanding = opening_balance_paise
                  + expenses (purchases on card)
                  - refund / reimbursement (credits back to card)
                  - incoming transfers (bill payments / cc_payment to card)
                  + outgoing transfers (rare cash advance / reversal out)
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.transaction import Transaction


def compute_account_balances(
    db: Session,
    *,
    user_id: str | None = None,
    include_archived: bool = False,
) -> dict[str, int]:
    """Compute exact current balance in paise for every account belonging to user_id."""
    acct_query = select(Account)
    if user_id is not None:
        acct_query = acct_query.where(Account.user_id == user_id)
    if not include_archived:
        acct_query = acct_query.where(Account.is_archived.is_(False))
    accounts = list(db.execute(acct_query).scalars().all())
    if not accounts:
        return {}

    acct_map = {a.id: a for a in accounts}
    balances: dict[str, int] = {a.id: a.opening_balance_paise for a in accounts}

    tx_stmt = select(Transaction).where(Transaction.status == "posted")
    if user_id is not None:
        tx_stmt = tx_stmt.where(Transaction.user_id == user_id)
    txs = list(db.execute(tx_stmt).scalars().all())

    for tx in txs:
        amt = tx.amount_paise
        t = tx.transaction_type

        src = acct_map.get(tx.account_id)
        dst = acct_map.get(tx.to_account_id) if tx.to_account_id else None

        if src is not None:
            is_cc = src.account_type == "credit_card"
            if t == "expense":
                balances[src.id] += amt if is_cc else -amt
            elif t in {"income", "refund", "reimbursement"}:
                balances[src.id] += -amt if is_cc else amt
            elif t == "investment":
                balances[src.id] += amt if is_cc else -amt
            elif t == "transfer":
                balances[src.id] += amt if is_cc else -amt

        if t == "transfer" and dst is not None:
            is_cc_dst = dst.account_type == "credit_card"
            balances[dst.id] += -amt if is_cc_dst else amt

    return balances


def compute_account_balance(db: Session, account_id: str, user_id: str | None = None) -> int:
    """Return exact current balance in paise for a single account."""
    account = db.get(Account, account_id)
    if account is None or (user_id is not None and account.user_id != user_id):
        return 0
    return compute_account_balances(db, user_id=account.user_id, include_archived=True).get(
        account_id, account.opening_balance_paise
    )


def compute_monthly_tx_deltas(
    txs: list[Transaction],
) -> dict[str, int]:
    """Compute income, gross_expense, refunds, net_expense, investments, transfers in paise.

    Note: Internal transfers and investments are NEVER added to net_expense.
    Refunds and reimbursements reduce net_expense (clamped at 0 for display only if needed;
    exact signed net is kept accurately).
    """
    totals = defaultdict(int)
    for tx in txs:
        if tx.status != "posted":
            continue
        amt = tx.amount_paise
        t = tx.transaction_type
        if t == "income":
            totals["income_paise"] += amt
        elif t == "expense":
            totals["gross_expense_paise"] += amt
        elif t in {"refund", "reimbursement"}:
            totals["refund_reimbursement_paise"] += amt
        elif t == "investment":
            totals["investment_paise"] += amt
        elif t == "transfer":
            totals["transfer_paise"] += amt

    income = totals["income_paise"]
    gross_exp = totals["gross_expense_paise"]
    refunds = totals["refund_reimbursement_paise"]
    net_exp = max(0, gross_exp - refunds)
    inv = totals["investment_paise"]
    surplus = income - net_exp - inv

    return {
        "income_paise": income,
        "gross_expense_paise": gross_exp,
        "refund_reimbursement_paise": refunds,
        "expense_paise": net_exp,
        "investment_paise": inv,
        "transfer_paise": totals["transfer_paise"],
        "remaining_balance_paise": surplus,
        "net_savings_paise": income - net_exp,
    }

"""Pure-Python PDF report generator using reportlab (zero browser/GTK deps on Windows)."""

from __future__ import annotations

import calendar
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import format_inr
from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction
from app.services.balance_service import compute_monthly_tx_deltas


def _pdf_money(paise: int) -> str:
    # Standard Helvetica lacks the ₹ glyph in some PDF viewers; use "INR " for guaranteed crispness.
    return format_inr(paise, symbol="INR ")


def generate_monthly_pdf_report(db: Session, year: int, month: int, user_id: str | None = None) -> bytes:
    """Build a crisp printable PDF financial summary for a given month."""
    last_day = calendar.monthrange(year, month)[1]
    start = f"{year:04d}-{month:02d}-01"
    end = f"{year:04d}-{month:02d}-{last_day:02d}"
    stmt = select(Transaction).where(
        Transaction.status == "posted", Transaction.tx_date >= start, Transaction.tx_date <= end
    )
    if user_id is not None:
        stmt = stmt.where(Transaction.user_id == user_id)
    txs = list(db.execute(stmt.order_by(Transaction.tx_date.asc())).scalars().all())
    deltas = compute_monthly_tx_deltas(txs)
    cat_stmt = select(Category)
    acc_stmt = select(Account)
    if user_id is not None:
        cat_stmt = cat_stmt.where(Category.user_id == user_id)
        acc_stmt = acc_stmt.where(Account.user_id == user_id)
    cats = {c.id: c.name for c in db.execute(cat_stmt).scalars().all()}
    accs = {a.id: a.name for a in db.execute(acc_stmt).scalars().all()}

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"MyMoney Report {calendar.month_name[month]} {year}")
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"MyMoney — Financial Report ({calendar.month_name[month]} {year})", styles["Title"]),
        Spacer(1, 8),
        Paragraph("Offline local report. Household expenses exclude investments and internal transfers.", styles["Normal"]),
        Spacer(1, 14),
    ]

    summary_data = [
        ["Metric", "Amount"],
        ["Income", _pdf_money(deltas["income_paise"])],
        ["Household Expenses (Net)", _pdf_money(deltas["expense_paise"])],
        ["Investments", _pdf_money(deltas["investment_paise"])],
        ["Internal Transfers / CC Payments", _pdf_money(deltas["transfer_paise"])],
        ["Remaining Balance", _pdf_money(deltas["remaining_balance_paise"])],
    ]
    summary_table = Table(summary_data, colWidths=[260, 180])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.extend([summary_table, Spacer(1, 18), Paragraph("Transactions", styles["Heading2"]), Spacer(1, 6)])

    if not txs:
        elements.append(Paragraph("No posted transactions in this period.", styles["Normal"]))
    else:
        rows = [["Date", "Type", "Description", "Category / Account", "Amount"]]
        for tx in txs[:250]:
            meta = cats.get(tx.category_id or "", "") or accs.get(tx.account_id, "")
            rows.append(
                [
                    tx.tx_date,
                    tx.transaction_type.title(),
                    tx.description[:40],
                    meta[:26],
                    _pdf_money(tx.amount_paise),
                ]
            )
        tx_table = Table(rows, colWidths=[66, 68, 150, 118, 96], repeatRows=1)
        tx_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#10b981")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(tx_table)

    doc.build(elements)
    return buf.getvalue()

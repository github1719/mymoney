import type { QueryClient } from "@tanstack/react-query";

/** Invalidate all financial queries so dashboard, lists, budgets & reports update instantly. */
export function invalidateFinanceQueries(qc: QueryClient): void {
  const keys = [
    "dashboard",
    "transactions",
    "accounts",
    "categories",
    "investments",
    "investment-summary",
    "budgets",
    "budget-history",
    "reports",
    "net-worth",
    "net-worth-history",
    "assets",
    "liabilities",
    "recurring",
    "calendar",
  ];
  for (const key of keys) {
    void qc.invalidateQueries({ queryKey: [key] });
  }
}

export function todayIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export const PAYMENT_METHODS: { value: string; label: string }[] = [
  { value: "upi", label: "UPI" },
  { value: "cash", label: "Cash" },
  { value: "credit_card", label: "Credit Card" },
  { value: "debit_card", label: "Debit Card" },
  { value: "net_banking", label: "Net Banking" },
  { value: "auto_debit", label: "Auto Debit" },
  { value: "other", label: "Other" },
];

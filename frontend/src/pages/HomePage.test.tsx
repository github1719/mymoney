import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HomePage } from "./HomePage";

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

describe("HomePage Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverMock;
  });

  it("renders dashboard KPIs, separation label, and recent transactions", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          period: {
            scope: "month",
            year: 2026,
            month: 12,
            start_date: "2026-12-01",
            end_date: "2026-12-31",
            label: "December 2026",
            today_date: "2026-12-27",
          },
          kpis: {
            income_paise: 9500000,
            expense_paise: 500000,
            gross_expense_paise: 550000,
            refund_reimbursement_paise: 50000,
            remaining_balance_paise: 7500000,
            total_savings_paise: 18150000,
            investment_amount_paise: 1500000,
            transfer_amount_paise: 1250000,
            today_expense_paise: 30000,
            savings_rate_pct: 94.7,
            net_savings_paise: 9000000,
          },
          budget: {
            has_budget: true,
            limit_paise: 2000000,
            spent_paise: 500000,
            remaining_paise: 1500000,
            utilization_pct: 25.0,
            alert_threshold_pct: 80,
            status: "ok",
          },
          expense_breakdown: [
            {
              category_id: "c1",
              name: "Petrol",
              color: "#f97316",
              icon: "fuel",
              amount_paise: 400000,
              percentage: 80,
              is_archived: false,
            },
          ],
          income_vs_expense: [
            {
              period_key: "2026-12",
              label: "Dec '26",
              income_paise: 9500000,
              expense_paise: 500000,
              investment_paise: 1500000,
            },
          ],
          spending_trend: [
            { date_key: "2026-12-27", label: "27", expense_paise: 30000 },
          ],
          accounts: [
            {
              id: "a1",
              name: "HDFC Savings",
              account_type: "savings",
              institution: "HDFC",
              icon: "wallet",
              color: "#0ea5e9",
              balance_paise: 18150000,
              is_liability: false,
              credit_limit_paise: null,
            },
          ],
          investment_summary: {
            holdings_count: 1,
            total_invested_paise: 5000000,
            current_value_paise: 5750000,
            has_manual_valuation: true,
            unrealized_gain_paise: 750000,
            unrealized_gain_pct: 15,
            last_valued_at: "2026-12-15T10:00:00+00:00",
          },
          recent_transactions: [
            {
              id: "t1",
              transaction_type: "transfer",
              transfer_subtype: "cc_payment",
              amount_paise: 250000,
              tx_date: "2026-12-10",
              description: "CC Bill Payment",
              payment_method: "net_banking",
              account_name: "HDFC Savings",
              to_account_name: "ICICI Card",
              category_name: null,
              category_color: null,
              is_split: false,
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <HomePage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("₹95,000.00")).toBeInTheDocument();
    expect(screen.getByText("₹5,000.00")).toBeInTheDocument();
    expect(screen.getByText("₹75,000.00")).toBeInTheDocument();
    expect(screen.getByText("₹15,000.00")).toBeInTheDocument();
    expect(screen.getByText("94.7%")).toBeInTheDocument();
    expect(screen.getByText("CC Payment")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("HDFC Savings")).toBeInTheDocument();
  });
});

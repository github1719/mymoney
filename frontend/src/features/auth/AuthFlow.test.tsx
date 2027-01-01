import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Phase 3 Auth Flow & Layout", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverMock;
  });

  it("shows first-run SetupPage when uninitialized", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          initialized: false,
          authenticated: false,
          pin_enabled: false,
          is_remote: false,
          app_name: "MyMoney",
          version: "0.2.0",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderWithQuery(<App />);
    expect(await screen.findByText("Welcome to MyMoney")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create Local Account/i })).toBeInTheDocument();
  });

  it("shows LoginPage with Quick PIN toggle when initialized and PIN enabled", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          initialized: true,
          authenticated: false,
          pin_enabled: true,
          is_remote: false,
          app_name: "MyMoney",
          version: "0.2.0",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderWithQuery(<App />);
    expect(await screen.findByLabelText("Enter PIN")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));
    expect(screen.getByLabelText("Username")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Sign Up/i }));
    expect(screen.getByRole("button", { name: /Create Account/i })).toBeInTheDocument();
  });

  it("renders sidebar and bottom nav with 5 primary routes when authenticated", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            initialized: true,
            authenticated: true,
            pin_enabled: false,
            is_remote: false,
            app_name: "MyMoney",
            version: "0.2.0",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            user: {
              id: "u1",
              username: "shahzad",
              display_name: "Shahzad",
              pin_enabled: false,
              created_at: "2026-12-27T10:00:00+00:00",
            },
            csrf_token: "csrf-123",
            session: {
              id: "s1",
              device_label: "Windows Browser",
              ip_address: "127.0.0.1",
              is_remote: false,
              created_at: "2026-12-27T10:00:00+00:00",
              last_seen_at: "2026-12-27T10:00:00+00:00",
              expires_at: "2026-12-27T22:00:00+00:00",
              is_current: true,
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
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
              income_paise: 0,
              expense_paise: 0,
              gross_expense_paise: 0,
              refund_reimbursement_paise: 0,
              remaining_balance_paise: 0,
              total_savings_paise: 0,
              investment_amount_paise: 0,
              transfer_amount_paise: 0,
              today_expense_paise: 0,
              savings_rate_pct: 0,
              net_savings_paise: 0,
            },
            budget: {
              has_budget: false,
              limit_paise: 0,
              spent_paise: 0,
              remaining_paise: 0,
              utilization_pct: 0,
              alert_threshold_pct: 80,
              status: "none",
            },
            expense_breakdown: [],
            income_vs_expense: [],
            spending_trend: [],
            accounts: [],
            investment_summary: {
              holdings_count: 0,
              total_invested_paise: 0,
              current_value_paise: 0,
              has_manual_valuation: false,
              unrealized_gain_paise: null,
              unrealized_gain_pct: null,
              last_valued_at: null,
            },
            recent_transactions: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    renderWithQuery(<App />);
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary navigation" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Mobile navigation" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByRole("link", { name: "Transactions" }).length).toBeGreaterThanOrEqual(2);
      expect(screen.getAllByRole("link", { name: "Reports" }).length).toBeGreaterThanOrEqual(2);
      expect(screen.getAllByRole("link", { name: "Investments" }).length).toBeGreaterThanOrEqual(2);
      expect(screen.getAllByRole("link", { name: "Settings" }).length).toBeGreaterThanOrEqual(2);
    });
  });

  it("displays Server unavailable banner when fetch fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Network down"));
    renderWithQuery(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Server unavailable/i);
  });
});

export interface PeriodInfo {
  scope: "month" | "year";
  year: number;
  month: number | null;
  start_date: string;
  end_date: string;
  label: string;
  today_date: string;
}

export interface DashboardKPIs {
  income_paise: number;
  expense_paise: number;
  gross_expense_paise: number;
  refund_reimbursement_paise: number;
  remaining_balance_paise: number;
  total_savings_paise: number;
  investment_amount_paise: number;
  transfer_amount_paise: number;
  today_expense_paise: number;
  savings_rate_pct: number;
  net_savings_paise: number;
}

export interface BudgetSummary {
  has_budget: boolean;
  limit_paise: number;
  spent_paise: number;
  remaining_paise: number;
  utilization_pct: number;
  alert_threshold_pct: number;
  status: "none" | "ok" | "warning" | "exceeded";
}

export interface CategorySlice {
  category_id: string | null;
  name: string;
  color: string;
  icon: string;
  amount_paise: number;
  percentage: number;
  is_archived: boolean;
}

export interface MonthlyBarPoint {
  period_key: string;
  label: string;
  income_paise: number;
  expense_paise: number;
  investment_paise: number;
}

export interface TrendPoint {
  date_key: string;
  label: string;
  expense_paise: number;
}

export interface AccountBalanceItem {
  id: string;
  name: string;
  account_type: string;
  institution: string | null;
  icon: string;
  color: string;
  balance_paise: number;
  is_liability: boolean;
  credit_limit_paise: number | null;
}

export interface InvestmentSummary {
  holdings_count: number;
  total_invested_paise: number;
  current_value_paise: number;
  has_manual_valuation: boolean;
  unrealized_gain_paise: number | null;
  unrealized_gain_pct: number | null;
  last_valued_at: string | null;
}

export interface RecentTransactionItem {
  id: string;
  transaction_type: string;
  transfer_subtype: string | null;
  amount_paise: number;
  tx_date: string;
  description: string;
  payment_method: string;
  account_name: string;
  to_account_name: string | null;
  category_name: string | null;
  category_color: string | null;
  is_split: boolean;
}

export interface DashboardResponse {
  period: PeriodInfo;
  kpis: DashboardKPIs;
  budget: BudgetSummary;
  expense_breakdown: CategorySlice[];
  income_vs_expense: MonthlyBarPoint[];
  spending_trend: TrendPoint[];
  accounts: AccountBalanceItem[];
  investment_summary: InvestmentSummary;
  recent_transactions: RecentTransactionItem[];
}

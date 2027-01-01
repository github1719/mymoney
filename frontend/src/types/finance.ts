export type CategoryGroup = "expense" | "income" | "investment";
export type TxType = "expense" | "income" | "transfer" | "refund" | "reimbursement" | "investment";
export type AccountType = "cash" | "savings" | "bank" | "upi" | "credit_card" | "other";
export type PaymentMethod =
  | "cash"
  | "upi"
  | "debit_card"
  | "credit_card"
  | "net_banking"
  | "auto_debit"
  | "other";

export interface CategoryAlias {
  id: string;
  alias: string;
}

export interface Category {
  id: string;
  group_type: CategoryGroup;
  name: string;
  slug: string;
  icon: string;
  color: string;
  description: string | null;
  sort_order: number;
  is_active: boolean;
  is_archived: boolean;
  is_system: boolean;
  usage_count: number;
  aliases: CategoryAlias[];
}

export interface CreditCardMeta {
  credit_limit_paise: number;
  billing_cycle_day: number | null;
  due_day: number | null;
  issuer: string | null;
  network: string | null;
  last4: string | null;
}

export interface Account {
  id: string;
  name: string;
  account_type: AccountType;
  institution: string | null;
  account_last4: string | null;
  opening_balance_paise: number;
  opening_balance_date: string;
  current_balance_paise: number;
  is_liability: boolean;
  is_archived: boolean;
  include_in_net_worth: boolean;
  icon: string;
  color: string;
  sort_order: number;
  notes: string | null;
  credit_card: CreditCardMeta | null;
}

export interface TransactionSplit {
  id: string;
  category_id: string;
  category_name: string;
  category_color: string;
  amount_paise: number;
  notes: string | null;
}

export interface Transaction {
  id: string;
  transaction_type: TxType;
  transfer_subtype: string | null;
  amount_paise: number;
  amount_str: string;
  tx_date: string;
  occurred_at: string;
  description: string;
  notes: string | null;
  payment_method: PaymentMethod;
  account_id: string;
  account_name: string;
  to_account_id: string | null;
  to_account_name: string | null;
  category_id: string | null;
  category_name: string | null;
  category_color: string | null;
  category_icon: string | null;
  is_split: boolean;
  splits: TransactionSplit[];
  original_transaction_id: string | null;
  recurring_id: string | null;
  status: string;
}

export interface TransactionListResponse {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  summary_income_paise: number;
  summary_expense_paise: number;
  summary_investment_paise: number;
  summary_transfer_paise: number;
}

export interface QuickSuggestResponse {
  suggested_category_id: string | null;
  suggested_category_name: string | null;
  matched_alias: string | null;
  last_used_account_id: string | null;
  last_used_payment_method: PaymentMethod | null;
  top_categories: { id: string; name: string; color: string }[];
}

export interface Investment {
  id: string;
  name: string;
  category_id: string;
  category_name: string;
  category_color: string;
  institution: string | null;
  account_ref: string | null;
  units: string | null;
  invested_paise: number;
  current_value_paise: number | null;
  effective_value_paise: number;
  unrealized_gain_paise: number | null;
  unrealized_gain_pct: number | null;
  last_valued_at: string | null;
  is_archived: boolean;
  notes: string | null;
}

export interface InvestmentSummary {
  holdings_count: number;
  total_invested_paise: number;
  current_value_paise: number;
  has_manual_valuation: boolean;
  unrealized_gain_paise: number | null;
  unrealized_gain_pct: number | null;
  allocation: {
    category_id: string;
    category_name: string;
    color: string;
    invested_paise: number;
    value_paise: number;
    percentage: number;
  }[];
}

export interface BudgetItem {
  id: string;
  year: number;
  month: number;
  category_id: string | null;
  category_name: string;
  category_color: string;
  limit_paise: number;
  spent_paise: number;
  remaining_paise: number;
  utilization_pct: number;
  alert_threshold_pct: number;
  status: "ok" | "warning" | "exceeded";
  notes: string | null;
}

export interface BudgetsMonthResponse {
  year: number;
  month: number;
  overall: BudgetItem | null;
  total_household_spent_paise: number;
  categories: BudgetItem[];
}

export interface RecurringRule {
  id: string;
  title: string;
  transaction_type: "expense" | "income" | "transfer" | "investment";
  amount_paise: number;
  category_id: string | null;
  category_name: string | null;
  category_color: string | null;
  account_id: string;
  account_name: string;
  to_account_id: string | null;
  payment_method: PaymentMethod;
  frequency: "daily" | "weekly" | "monthly" | "yearly";
  interval: number;
  start_date: string;
  end_date: string | null;
  next_due_date: string;
  last_posted_date: string | null;
  is_active: boolean;
  notes: string | null;
}

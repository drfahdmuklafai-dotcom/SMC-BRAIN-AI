export type ScreenId =
  | 'dashboard'
  | 'connections_settings'
  | 'ai_engine'
  | 'market_analysis'
  | 'market_watch'
  | 'open_positions'
  | 'trade_history'
  | 'money_management'
  | 'risk_management'
  | 'trading_settings'
  | 'ai_learning'
  | 'notifications_settings'
  | 'audit_logs'
  | 'general_settings';

export interface VaultSecretStatus {
  configured: boolean;
  source: 'vault' | 'env' | 'none';
  masked: string;
  updated_at?: string | null;
}

export interface ConnectionsStatusPayload {
  mt5: {
    connected: boolean;
    price_feed_active: boolean;
    fresh_symbols_count: number;
    total_symbols_count: number;
    latest_price_at: string | null;
    backend_url: string;
    account_login: string;
    server_name: string;
    last_heartbeat_at: string | null;
    secret_status: VaultSecretStatus;
  };
  gemini: {
    model: string;
    configured: boolean;
    secret_status: VaultSecretStatus;
    last_test: { ok: boolean; message: string; tested_at: string } | null;
  };
  whatsapp: {
    configured: boolean;
    access_token: VaultSecretStatus;
    phone_number_id: VaultSecretStatus;
    verify_token: VaultSecretStatus;
    app_secret: VaultSecretStatus;
    allowed_numbers: VaultSecretStatus;
    last_test: { ok: boolean; message: string; tested_at: string } | null;
  };
}

export interface MarketSymbolRecord {
  symbol: string;
  digits: number;
  point: number;
  tick_size: number;
  tick_value: number;
  contract_size: number;
  volume_min: number;
  volume_max: number;
  volume_step: number;
  spread_points: number;
  stops_level: number;
  bid: number;
  ask: number;
  updated_at: string;
}

export interface SystemConfig {
  trading_mode: 'MANUAL' | 'AUTO_EXECUTION' | 'AUTO_SIGNALS_WITH_APPROVAL';
  live_trading_enabled: boolean;
  paper_test_mode: boolean;
  trade_mode: 'SINGLE' | 'MULTIPLE';
  max_open_trades: number;
  monitored_pairs: string[];
  analysis_timeframes: string[];
  risk_preset: string;
  risk_amount_usd: number;
  multipliers_enabled: boolean;
  multiplier_factor: number;
  max_multiplier_steps: number;
  max_trade_amount_usd: number;
  max_consecutive_losses: number;
  max_total_exposure_usd: number;
  daily_loss_limit_usd: number;
  daily_loss_action: 'HALT_NEW_ONLY' | 'HALT_AND_CLOSE_SYSTEM';
  min_signal_score: number;
  max_spread_points: number;
  max_slippage_points: number;
  whatsapp_notifications_enabled: boolean;
}

export interface DailyProtectionState {
  is_halted: number;
  halt_reason: string;
  halted_at: string | null;
  broker_day_start: string;
  realized_pnl_today: number;
  floating_pnl: number;
  commission_today: number;
  swap_today: number;
  total_daily_loss: number;
  consecutive_losses: number;
  current_multiplier_step: number;
  reset_required: number;
}

export interface Mt5BridgeState {
  connected: boolean;
  account_login: string;
  server_name: string;
  broker_company: string;
  account_currency: string;
  balance: number;
  equity: number;
  margin: number;
  free_margin: number;
  margin_level: number;
  is_demo: number;
  ea_version: string;
  broker_time: string;
  last_heartbeat_at: string | null;
}

export interface TradeRecord {
  trade_id: string;
  mt5_ticket: number | null;
  symbol: string;
  timeframe: string;
  direction: 'BUY' | 'SELL';
  lot_size: number;
  open_price: number;
  close_price: number | null;
  sl: number;
  tp: number;
  commission: number;
  swap: number;
  profit_usd: number;
  status: 'OPEN' | 'CLOSED';
  is_system_trade: number;
  is_test_mode: number;
  smc_pattern: string;
  win_loss_reason: string;
  opened_at: string;
  closed_at: string | null;
}

export interface SignalRecord {
  signal_id: string;
  symbol: string;
  timeframe: string;
  htf_timeframe: string;
  direction: 'BUY' | 'SELL';
  status: string;
  entry_price: number;
  stop_loss: number;
  take_profit: number;
  sl_pips: number;
  risk_reward: number;
  score: number;
  reason_summary: string;
  created_at: string;
  expires_at: string;
}

export interface DashboardPayload {
  config: SystemConfig;
  daily_protection: DailyProtectionState;
  mt5_bridge: Mt5BridgeState;
  open_trades: TradeRecord[];
  pending_signals: SignalRecord[];
  recent_closed_trades: TradeRecord[];
  whatsapp_configured: boolean;
}

export interface LearningReport {
  total_closed_trades: number;
  wins: number;
  losses: number;
  win_rate: number;
  profit_factor: number;
  net_profit_usd: number;
  data_sufficient: boolean;
  min_required_trades: number;
  auto_risk_modification_allowed: boolean;
  by_symbol: Array<{ key: string; trades: number; wins: number; win_rate: number; net_pnl: number }>;
  by_timeframe: Array<{ key: string; trades: number; wins: number; win_rate: number; net_pnl: number }>;
  by_pattern: Array<{ key: string; trades: number; wins: number; win_rate: number; net_pnl: number }>;
  recommendations: string[];
  generated_at: string;
}

export interface AuditLogRecord {
  id: number;
  actor: string;
  actor_type: string;
  action: string;
  resource: string;
  details_json: string;
  severity: string;
  created_at: string;
}

-- WifiYar schema v1. Timestamps: UTC ISO-8601 text. Money: INTEGER in configured currency unit.
CREATE TABLE branches(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);

CREATE TABLE routers(
  id INTEGER PRIMARY KEY, branch_id INTEGER NOT NULL REFERENCES branches(id),
  code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  host TEXT NOT NULL, port INTEGER NOT NULL DEFAULT 8729,
  use_tls INTEGER NOT NULL DEFAULT 1, tls_verify INTEGER NOT NULL DEFAULT 1, tls_fingerprint TEXT,
  username TEXT NOT NULL,
  secret_ref TEXT NOT NULL,
  hotspot_server TEXT NOT NULL DEFAULT 'hotspot1',
  login_mode TEXT NOT NULL DEFAULT 'api' CHECK(login_mode IN ('api','form')),
  user_prefix TEXT NOT NULL DEFAULT 'wy',
  enabled INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'unknown', last_ok_at TEXT, last_error TEXT,
  router_uptime_s INTEGER, last_poll_at TEXT, created_at TEXT NOT NULL);

CREATE TABLE staff(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('owner','manager','cashier','support')),
  password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  must_change_password INTEGER NOT NULL DEFAULT 0,
  failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until TEXT,
  branch_id INTEGER REFERENCES branches(id),
  created_at TEXT NOT NULL, last_login_at TEXT);

CREATE TABLE accounts(
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL DEFAULT 'registered' CHECK(kind IN ('registered','voucher')),
  phone TEXT UNIQUE, name TEXT NOT NULL,
  password_hash TEXT, login_code_hash TEXT UNIQUE,
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended')),
  branch_id INTEGER REFERENCES branches(id), ext_ref TEXT,
  failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until TEXT,
  created_at TEXT NOT NULL, last_login_at TEXT);

CREATE TABLE plans(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  price INTEGER NOT NULL CHECK(price>=0),
  time_seconds INTEGER NOT NULL DEFAULT 0 CHECK(time_seconds>=0),
  data_bytes   INTEGER NOT NULL DEFAULT 0 CHECK(data_bytes>=0),
  validity_seconds INTEGER NOT NULL DEFAULT 0 CHECK(validity_seconds>=0),
  down_kbps INTEGER NOT NULL CHECK(down_kbps>0), up_kbps INTEGER NOT NULL CHECK(up_kbps>0),
  devices INTEGER NOT NULL DEFAULT 1 CHECK(devices>=1),
  sell_online INTEGER NOT NULL DEFAULT 1, sell_cashier INTEGER NOT NULL DEFAULT 1,
  branch_id INTEGER REFERENCES branches(id), active INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 100,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  CHECK(time_seconds>0 OR data_bytes>0));

CREATE TABLE discounts(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, code TEXT UNIQUE,
  kind TEXT NOT NULL CHECK(kind IN ('percent','fixed')), value INTEGER NOT NULL CHECK(value>0),
  plan_id INTEGER REFERENCES plans(id), channel TEXT CHECK(channel IN ('online','cashier')),
  starts_at TEXT, ends_at TEXT, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);

CREATE TABLE orders(
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE,
  account_id INTEGER REFERENCES accounts(id),
  channel TEXT NOT NULL CHECK(channel IN ('online','cashier')),
  kind TEXT NOT NULL DEFAULT 'credit' CHECK(kind IN ('credit','token')),
  status TEXT NOT NULL CHECK(status IN ('created','awaiting_payment','paid','failed','expired','cancelled','partially_refunded','refunded')),
  plan_id INTEGER NOT NULL REFERENCES plans(id), plan_snapshot TEXT NOT NULL,
  quantity INTEGER NOT NULL DEFAULT 1 CHECK(quantity>=1),
  list_amount INTEGER NOT NULL, discount_amount INTEGER NOT NULL DEFAULT 0, amount INTEGER NOT NULL CHECK(amount>=0),
  discount_id INTEGER REFERENCES discounts(id), currency TEXT NOT NULL,
  payment_method TEXT NOT NULL CHECK(payment_method IN ('gateway','cash','pos','transfer','complimentary')),
  staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id),
  idem_scope TEXT, idem_key TEXT, idem_hash TEXT, note TEXT,
  created_at TEXT NOT NULL, paid_at TEXT, refunded_amount INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX ux_orders_idem ON orders(idem_scope, idem_key) WHERE idem_key IS NOT NULL;
CREATE INDEX ix_orders_created ON orders(created_at);
CREATE INDEX ix_orders_account ON orders(account_id);

CREATE TABLE payments(
  id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
  gateway TEXT NOT NULL, authority TEXT NOT NULL UNIQUE,
  amount INTEGER NOT NULL, gateway_amount INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('initiated','callback_failed','verifying','verify_pending','verified','failed')),
  transaction_id TEXT, card_pan TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, verified_at TEXT);
CREATE UNIQUE INDEX ux_payments_txn ON payments(gateway, transaction_id) WHERE transaction_id IS NOT NULL;
CREATE INDEX ix_payments_order ON payments(order_id);

CREATE TABLE credit_grants(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id),
  order_id INTEGER REFERENCES orders(id), token_id INTEGER,
  source TEXT NOT NULL CHECK(source IN ('online','cashier','token','adjustment','import')),
  plan_id INTEGER REFERENCES plans(id), plan_name TEXT NOT NULL,
  time_total_s INTEGER, time_left_s INTEGER,
  data_total_b INTEGER, data_left_b INTEGER,
  down_kbps INTEGER NOT NULL, up_kbps INTEGER NOT NULL, devices INTEGER NOT NULL,
  branch_id INTEGER REFERENCES branches(id),
  price_paid INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, expires_at TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','exhausted','expired','revoked')),
  closed_at TEXT, note TEXT);
CREATE INDEX ix_grants_account ON credit_grants(account_id, status);

CREATE TABLE usage_records(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, router_id INTEGER NOT NULL,
  grant_id INTEGER REFERENCES credit_grants(id),
  seconds INTEGER NOT NULL, bytes_in INTEGER NOT NULL, bytes_out INTEGER NOT NULL, recorded_at TEXT NOT NULL);
CREATE INDEX ix_usage_time ON usage_records(recorded_at);

CREATE TABLE tokens(
  id INTEGER PRIMARY KEY, public_no TEXT NOT NULL UNIQUE, code_hash TEXT NOT NULL UNIQUE,
  order_id INTEGER REFERENCES orders(id), plan_id INTEGER NOT NULL REFERENCES plans(id), plan_snapshot TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'unused' CHECK(status IN ('unused','redeemed','revoked','expired')),
  redeem_by TEXT, account_id INTEGER REFERENCES accounts(id), redeemed_at TEXT,
  branch_id INTEGER REFERENCES branches(id), batch_id TEXT,
  created_by INTEGER REFERENCES staff(id), created_at TEXT NOT NULL);

CREATE TABLE refunds(
  id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id), amount INTEGER NOT NULL CHECK(amount>0),
  method TEXT NOT NULL, reason TEXT NOT NULL, revoke_credit INTEGER NOT NULL DEFAULT 1,
  staff_id INTEGER REFERENCES staff(id), created_at TEXT NOT NULL);

CREATE TABLE ledger_transactions(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_type TEXT NOT NULL, ref_id INTEGER NOT NULL,
  branch_id INTEGER, memo TEXT, occurred_at TEXT NOT NULL, currency TEXT NOT NULL);
CREATE TABLE ledger_lines(
  id INTEGER PRIMARY KEY, txn_id INTEGER NOT NULL REFERENCES ledger_transactions(id),
  account_code TEXT NOT NULL, debit INTEGER NOT NULL DEFAULT 0, credit INTEGER NOT NULL DEFAULT 0,
  CHECK(debit>=0 AND credit>=0 AND (debit=0 OR credit=0)));
CREATE INDEX ix_ledger_ref ON ledger_transactions(ref_type, ref_id);
CREATE TRIGGER trg_ledger_t_nodelete BEFORE DELETE ON ledger_transactions BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;
CREATE TRIGGER trg_ledger_t_noupdate BEFORE UPDATE ON ledger_transactions BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;
CREATE TRIGGER trg_ledger_l_nodelete BEFORE DELETE ON ledger_lines BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;
CREATE TRIGGER trg_ledger_l_noupdate BEFORE UPDATE ON ledger_lines BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;

CREATE TABLE devices(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), mac TEXT NOT NULL,
  label TEXT, first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, last_ip TEXT, user_agent TEXT,
  blocked INTEGER NOT NULL DEFAULT 0, UNIQUE(account_id, mac));

CREATE TABLE router_accounts(
  router_id INTEGER NOT NULL REFERENCES routers(id), account_id INTEGER NOT NULL REFERENCES accounts(id),
  hs_user TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'absent',
  profile TEXT, pushed_limit_uptime_s INTEGER, pushed_limit_bytes INTEGER,
  last_uptime_s INTEGER NOT NULL DEFAULT 0, last_bytes_in INTEGER NOT NULL DEFAULT 0, last_bytes_out INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL, PRIMARY KEY(router_id, account_id), UNIQUE(router_id, hs_user));

CREATE TABLE sessions(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), device_id INTEGER REFERENCES devices(id),
  router_id INTEGER NOT NULL REFERENCES routers(id), hs_user TEXT NOT NULL, router_session_id TEXT,
  mac TEXT, ip TEXT, started_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, ended_at TEXT, end_reason TEXT,
  bytes_in INTEGER NOT NULL DEFAULT 0, bytes_out INTEGER NOT NULL DEFAULT 0, uptime_s INTEGER NOT NULL DEFAULT 0);
CREATE INDEX ix_sessions_open ON sessions(router_id, ended_at);
CREATE INDEX ix_sessions_account ON sessions(account_id);

CREATE TABLE router_commands(
  id INTEGER PRIMARY KEY, router_id INTEGER NOT NULL REFERENCES routers(id), kind TEXT NOT NULL,
  account_id INTEGER, payload TEXT NOT NULL DEFAULT '{}', dedupe_key TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','running','done','dead')),
  attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 12,
  next_attempt_at TEXT NOT NULL, last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX ux_cmd_dedupe ON router_commands(dedupe_key) WHERE dedupe_key IS NOT NULL AND status IN ('pending','running');
CREATE INDEX ix_cmd_due ON router_commands(status, next_attempt_at);

CREATE TABLE notifications(
  id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), kind TEXT NOT NULL, message TEXT NOT NULL,
  dedupe_key TEXT UNIQUE, created_at TEXT NOT NULL, seen_at TEXT);

CREATE TABLE audit_log(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor_type TEXT NOT NULL, actor_id TEXT, actor_name TEXT,
  action TEXT NOT NULL, target_type TEXT, target_id TEXT, detail TEXT NOT NULL DEFAULT '{}',
  ip TEXT, ua TEXT, request_id TEXT, prev_hash TEXT NOT NULL, row_hash TEXT NOT NULL);
CREATE INDEX ix_audit_action ON audit_log(action);
CREATE TRIGGER trg_audit_nodelete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER trg_audit_noupdate BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;

CREATE TABLE web_sessions(
  id_hash TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('staff','customer','customer_api')),
  subject_id INTEGER, data TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, expires_at TEXT NOT NULL, ip TEXT, ua_hash TEXT, revoked_at TEXT);
CREATE INDEX ix_ws_subject ON web_sessions(kind, subject_id);

CREATE TABLE rate_limits(key TEXT NOT NULL, window_start INTEGER NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(key, window_start));

CREATE TABLE api_keys(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, key_id TEXT NOT NULL UNIQUE, secret_hash TEXT NOT NULL,
  scopes TEXT NOT NULL, per_minute INTEGER NOT NULL DEFAULT 120,
  created_by INTEGER REFERENCES staff(id), created_at TEXT NOT NULL, last_used_at TEXT, expires_at TEXT, revoked_at TEXT);

CREATE TABLE webhook_endpoints(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL, secret_ref TEXT NOT NULL,
  events TEXT NOT NULL DEFAULT '*', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE webhook_outbox(
  id INTEGER PRIMARY KEY, endpoint_id INTEGER NOT NULL REFERENCES webhook_endpoints(id),
  event_id TEXT NOT NULL, event_type TEXT NOT NULL, payload TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','delivered','dead')),
  attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT NOT NULL, last_error TEXT,
  created_at TEXT NOT NULL, delivered_at TEXT, UNIQUE(endpoint_id, event_id));

CREATE TABLE health_state(component TEXT PRIMARY KEY, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}', checked_at TEXT NOT NULL, since TEXT NOT NULL);
CREATE TABLE health_events(id INTEGER PRIMARY KEY, component TEXT NOT NULL, from_status TEXT, to_status TEXT NOT NULL, detail TEXT, ts TEXT NOT NULL);
CREATE TABLE backups(id INTEGER PRIMARY KEY, filename TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL);

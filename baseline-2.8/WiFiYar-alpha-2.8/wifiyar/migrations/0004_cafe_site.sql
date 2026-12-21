-- v5.0: one source of truth for website + cashier + manager + accounting.
-- config_meta.version is bumped by DATABASE TRIGGERS on every change of plans/discounts/menu/resources/settings, so no code path
-- (panel, API, CLI, import) can change pricing/policy without consumers noticing (ETag of /public/config, webhook config.changed).
CREATE TABLE config_meta(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, updated_at TEXT NOT NULL);
INSERT INTO config_meta VALUES(1, 1, strftime('%Y-%m-%dT%H:%M:%SZ','now'));
CREATE TABLE kv_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);           -- internal bookkeeping (does NOT bump the config version)
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT);
CREATE TABLE menu_items(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL DEFAULT '', price INTEGER NOT NULL CHECK(price>=0),
  active INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 100, branch_id INTEGER REFERENCES branches(id),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE resources(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'desk', capacity INTEGER NOT NULL DEFAULT 1 CHECK(capacity>=1),
  price_per_hour INTEGER NOT NULL CHECK(price_per_hour>=0), per_person INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
  branch_id INTEGER REFERENCES branches(id), sort_order INTEGER NOT NULL DEFAULT 100, description TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
-- Café purchases / reservation fees put on a customer's tab, collected later at the counter.
CREATE TABLE charges(
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE, account_id INTEGER NOT NULL REFERENCES accounts(id),
  staff_id INTEGER REFERENCES staff(id), branch_id INTEGER REFERENCES branches(id),
  kind TEXT NOT NULL CHECK(kind IN ('cafe','reservation','other')), ref_type TEXT, ref_id INTEGER,
  description TEXT NOT NULL, items TEXT NOT NULL DEFAULT '[]', amount INTEGER NOT NULL CHECK(amount>0), paid_amount INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','paid','void')),
  idem_scope TEXT, idem_key TEXT, idem_hash TEXT, created_at TEXT NOT NULL, voided_at TEXT, void_reason TEXT);
CREATE UNIQUE INDEX ux_charges_idem ON charges(idem_scope, idem_key) WHERE idem_key IS NOT NULL;
CREATE UNIQUE INDEX ux_charges_ref ON charges(ref_type, ref_id, kind) WHERE ref_type IS NOT NULL AND status<>'void';
CREATE INDEX ix_charges_account ON charges(account_id, status);
CREATE TABLE charge_payments(
  id INTEGER PRIMARY KEY, charge_id INTEGER NOT NULL REFERENCES charges(id), amount INTEGER NOT NULL CHECK(amount>0),
  method TEXT NOT NULL CHECK(method IN ('cash','pos','transfer')), staff_id INTEGER REFERENCES staff(id), receipt_id TEXT, created_at TEXT NOT NULL);
CREATE TABLE reservations(
  id INTEGER PRIMARY KEY, public_id TEXT NOT NULL UNIQUE, resource_id INTEGER NOT NULL REFERENCES resources(id), account_id INTEGER NOT NULL REFERENCES accounts(id),
  starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, people INTEGER NOT NULL DEFAULT 1 CHECK(people>=1),
  status TEXT NOT NULL CHECK(status IN ('pending','confirmed','rejected','cancelled','checked_in','completed','no_show')),
  source TEXT NOT NULL CHECK(source IN ('site','portal','cashier','api')), amount INTEGER NOT NULL DEFAULT 0, note TEXT,
  decided_via TEXT, decided_by INTEGER REFERENCES staff(id), decided_at TEXT, decision_note TEXT,
  idem_scope TEXT, idem_key TEXT, idem_hash TEXT, created_at TEXT NOT NULL);
CREATE UNIQUE INDEX ux_res_idem ON reservations(idem_scope, idem_key) WHERE idem_key IS NOT NULL;
CREATE INDEX ix_res_slot ON reservations(resource_id, starts_at, ends_at);
CREATE INDEX ix_res_account ON reservations(account_id);
-- Links between our records and an external system (accounting software, website, POS) + how far each consumer has acknowledged the journal.
CREATE TABLE external_refs(
  id INTEGER PRIMARY KEY, system TEXT NOT NULL, entity TEXT NOT NULL CHECK(entity IN ('customer','order','charge','plan')), entity_id INTEGER NOT NULL, ref TEXT NOT NULL, created_at TEXT NOT NULL,
  UNIQUE(system, entity, entity_id), UNIQUE(system, entity, ref));
CREATE TABLE sync_cursors(system TEXT PRIMARY KEY, journal_acked_id INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
CREATE TABLE notify_outbox(
  id INTEGER PRIMARY KEY, channel TEXT NOT NULL DEFAULT 'telegram', text TEXT NOT NULL, buttons TEXT, ref TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','dead')), attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at TEXT NOT NULL, last_error TEXT, created_at TEXT NOT NULL, sent_at TEXT);
CREATE INDEX ix_notify_due ON notify_outbox(status, next_attempt_at);
ALTER TABLE cash_shifts ADD COLUMN last_collection_id INTEGER NOT NULL DEFAULT 0;   -- tab collections are cash in the drawer too
ALTER TABLE accounts ADD COLUMN source TEXT NOT NULL DEFAULT 'portal';              -- portal | site | cashier | api | import
CREATE TRIGGER trg_cfg_plans_I AFTER INSERT ON plans BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_plans_U AFTER UPDATE ON plans BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_plans_D AFTER DELETE ON plans BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_discounts_I AFTER INSERT ON discounts BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_discounts_U AFTER UPDATE ON discounts BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_discounts_D AFTER DELETE ON discounts BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_menu_items_I AFTER INSERT ON menu_items BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_menu_items_U AFTER UPDATE ON menu_items BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_menu_items_D AFTER DELETE ON menu_items BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_resources_I AFTER INSERT ON resources BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_resources_U AFTER UPDATE ON resources BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_resources_D AFTER DELETE ON resources BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_settings_I AFTER INSERT ON settings BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_settings_U AFTER UPDATE ON settings BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;
CREATE TRIGGER trg_cfg_settings_D AFTER DELETE ON settings BEGIN UPDATE config_meta SET version=version+1, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1; END;

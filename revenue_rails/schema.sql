-- Revenue rails: multi-currency (USD / USDC / ETH) collection ledger.
-- PostgreSQL 15+. Amounts are integer base units per asset decimals
-- (USD: cents/2dp, USDC: 6dp, ETH: wei/18dp). Never floats.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE accounts(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  external_subject TEXT UNIQUE,
  system BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO accounts(id, external_subject, system)
VALUES ('00000000-0000-0000-0000-000000000000', 'system:incoming', true)
ON CONFLICT DO NOTHING;

CREATE TABLE assets(
  symbol TEXT PRIMARY KEY,
  decimals INT NOT NULL CHECK (decimals >= 0)
);
INSERT INTO assets(symbol, decimals) VALUES ('USD',2), ('USDC',6), ('ETH',18)
ON CONFLICT DO NOTHING;

CREATE TABLE orders(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id UUID NOT NULL REFERENCES accounts(id),
  offer_id TEXT NOT NULL,
  rail TEXT NOT NULL CHECK (rail IN ('stripe','onchain')),
  asset TEXT NOT NULL REFERENCES assets(symbol),
  chain_id INT NOT NULL DEFAULT 0,
  amount_base BIGINT NOT NULL CHECK (amount_base > 0),
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','awaiting_payment','paid','expired','refunded','failed')),
  quote_expires_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE deposit_addresses(
  address TEXT PRIMARY KEY,
  account_id UUID NOT NULL REFERENCES accounts(id),
  asset TEXT NOT NULL REFERENCES assets(symbol),
  chain_id INT NOT NULL,
  derivation_index INT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE payments(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  rail TEXT NOT NULL CHECK (rail IN ('stripe','onchain')),
  provider_ref TEXT NOT NULL,
  account_id UUID NOT NULL REFERENCES accounts(id),
  order_id UUID REFERENCES orders(id),
  asset TEXT NOT NULL REFERENCES assets(symbol),
  chain_id INT NOT NULL,
  amount_base BIGINT NOT NULL CHECK (amount_base > 0),
  status TEXT NOT NULL DEFAULT 'credited' CHECK (status IN ('credited','reorg_failed')),
  tx_hash TEXT,
  block_number BIGINT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (rail, provider_ref)
);

CREATE TABLE ledger_tx(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  memo TEXT NOT NULL,
  payment_id UUID REFERENCES payments(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ledger_entries(
  id BIGSERIAL PRIMARY KEY,
  tx_id UUID NOT NULL REFERENCES ledger_tx(id),
  account_id UUID NOT NULL REFERENCES accounts(id),
  asset TEXT NOT NULL REFERENCES assets(symbol),
  amount_base BIGINT NOT NULL CHECK (amount_base <> 0)
);
CREATE INDEX ledger_entries_account ON ledger_entries(account_id, asset);

CREATE VIEW balances AS
SELECT account_id, asset, SUM(amount_base) AS balance_base
FROM ledger_entries GROUP BY account_id, asset;

CREATE TABLE webhook_events(
  provider TEXT NOT NULL,
  event_id TEXT NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (provider, event_id)
);

CREATE TABLE watcher_checkpoints(
  chain_id INT PRIMARY KEY,
  last_block BIGINT NOT NULL,
  block_hash TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

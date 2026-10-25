-- 002_offers_quotes: quote lifecycle and price-change audit.
CREATE TABLE quotes(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  offer_id TEXT NOT NULL REFERENCES offers(id),
  order_id UUID NOT NULL UNIQUE REFERENCES orders(id),
  asset TEXT NOT NULL REFERENCES assets(symbol),
  chain_id INT NOT NULL,
  amount_base BIGINT NOT NULL CHECK (amount_base > 0),
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active','expired','consumed')),
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX quotes_order ON quotes(order_id);

CREATE TABLE offer_price_history(
  id BIGSERIAL PRIMARY KEY,
  offer_id TEXT NOT NULL REFERENCES offers(id),
  amount_base BIGINT NOT NULL CHECK (amount_base > 0),
  changed_by TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX offer_price_history_offer ON offer_price_history(offer_id);

-- Catalog changes must run with SET app.actor = '<principal>' so price history
-- records who approved each price. Unset falls back to an empty string.
CREATE OR REPLACE FUNCTION record_offer_price_change() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    INSERT INTO offer_price_history(offer_id, amount_base, changed_by)
    VALUES (NEW.id, NEW.amount_base, COALESCE(current_setting('app.actor', true), ''));
  ELSIF OLD.amount_base IS DISTINCT FROM NEW.amount_base THEN
    INSERT INTO offer_price_history(offer_id, amount_base, changed_by)
    VALUES (NEW.id, NEW.amount_base, COALESCE(current_setting('app.actor', true), ''));
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER offer_price_audit
AFTER INSERT OR UPDATE ON offers
FOR EACH ROW EXECUTE FUNCTION record_offer_price_change();

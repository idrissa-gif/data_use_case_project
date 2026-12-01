SET ROLE payments_svc;
SET search_path = payments;

CREATE TABLE payments (
    id            BIGSERIAL PRIMARY KEY,
    order_id      TEXT        NOT NULL,
    amount_cents  BIGINT      NOT NULL CHECK (amount_cents > 0),
    status        TEXT        NOT NULL CHECK (status IN ('paid','failed','refunded')),
    reason        TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_payments_order ON payments (order_id) WHERE status = 'paid';
CREATE INDEX idx_payments_status ON payments (status, created_at DESC);
RESET ROLE;

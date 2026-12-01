-- Native SOL invoices retain the exact USDC reference value and server quote.
-- Legacy invoices without a SOL quote remain readable, but cannot enter the SOL settlement path.
ALTER TABLE payment_invoices ADD COLUMN IF NOT EXISTS sol_quote_usdc_atomic bigint;
ALTER TABLE payment_invoices ADD COLUMN IF NOT EXISTS sol_quote_rate numeric;
ALTER TABLE payment_invoices ADD COLUMN IF NOT EXISTS sol_quoted_at timestamptz;
DO $migration$
BEGIN
IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='academy.payment_invoices'::regclass
                AND conname='payment_invoices_sol_quote_check') THEN
ALTER TABLE payment_invoices ADD CONSTRAINT payment_invoices_sol_quote_check CHECK (
    (sol_quote_usdc_atomic IS NULL AND sol_quote_rate IS NULL AND sol_quoted_at IS NULL)
    OR (
        asset='SOL' AND sol_quote_usdc_atomic IS NOT NULL AND sol_quote_usdc_atomic>0
        AND sol_quote_rate IS NOT NULL AND sol_quote_rate BETWEEN 0.01 AND 1000000
        AND sol_quoted_at IS NOT NULL AND sol_quoted_at<=created_at
        AND expires_at<=sol_quoted_at+interval '5 minutes'
        AND amount_atomic=ceil(sol_quote_usdc_atomic::numeric*1000/sol_quote_rate)
    )
);
END IF;
END;
$migration$;


-- Reporting and partner entitlements use USDC-equivalent amounts only.
CREATE OR REPLACE VIEW course_payment_accounting AS
SELECT id,student_id,plan,asset,
       CASE WHEN asset='USDC' THEN amount_atomic ELSE sol_quote_usdc_atomic END AS amount_atomic,
       amount_atomic AS received_atomic, reference,recipient,created_at,expires_at,signature,paid_at
FROM payment_invoices
WHERE asset='USDC' OR (asset='SOL' AND sol_quote_usdc_atomic IS NOT NULL);

-- Owner-only wallet compatibility trial, isolated from course and partner revenue.
CREATE TABLE IF NOT EXISTS sol_owner_pilot (
    id uuid PRIMARY KEY,
    owner_id bigint NOT NULL REFERENCES students(id),
    reference text UNIQUE NOT NULL,
    recipient text NOT NULL,
    amount_atomic bigint NOT NULL CHECK(amount_atomic=1000000),
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    signature text UNIQUE,
    verified_at timestamptz,
    CHECK(expires_at=created_at+interval '5 minutes'),
    CHECK((signature IS NULL)=(verified_at IS NULL))
);
CREATE INDEX IF NOT EXISTS sol_owner_pilot_owner_idx ON sol_owner_pilot(owner_id,created_at DESC);

-- Late confirmation is allowed exclusively for an isolated owner pilot.
ALTER TABLE sol_owner_pilot ADD COLUMN IF NOT EXISTS verified_late boolean NOT NULL DEFAULT false;

-- Acknowledged receipts are not settlements or proof of wallet compatibility.
CREATE TABLE IF NOT EXISTS sol_owner_receipt_note (
    pilot_id uuid PRIMARY KEY REFERENCES sol_owner_pilot(id),
    signature text UNIQUE NOT NULL,
    acknowledged_at timestamptz NOT NULL DEFAULT now()
);

-- Existing volumes. Empty relations have no event time, even with a CDC proof.
BEGIN;
ALTER TABLE platform.watermarks
    ALTER COLUMN watermark_ts DROP NOT NULL, ALTER COLUMN lag_seconds DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS complete_through TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS complete_lag_seconds DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS anchor_ts TIMESTAMPTZ;
ALTER TABLE platform.watermark_history
    ALTER COLUMN watermark_ts DROP NOT NULL, ALTER COLUMN lag_seconds DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS complete_through TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS complete_lag_seconds DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS anchor_ts TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS detail JSONB NOT NULL DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_wm_hist_anchor
    ON platform.watermark_history(dataset_id, anchor_ts DESC, id DESC);
COMMIT;

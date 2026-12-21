CREATE TABLE IF NOT EXISTS public.ai_training_telemetry_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    telemetry JSONB NOT NULL CHECK (jsonb_typeof(telemetry) = 'object')
);

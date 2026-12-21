CREATE TABLE IF NOT EXISTS public.ai_decision_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    telemetry JSONB NOT NULL CHECK (jsonb_typeof(telemetry) = 'object'),
    trust_score NUMERIC CHECK (trust_score BETWEEN 0 AND 1),
    decision TEXT NOT NULL CHECK (decision IN ('allow', 'verify', 'block', 'abstain')),
    explanation TEXT NOT NULL
);

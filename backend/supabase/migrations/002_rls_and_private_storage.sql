-- PramaanLens AI — Migration 002: Row Level Security (RLS) & Private Evidence Storage
-- All application access runs strictly through the FastAPI backend using server-side
-- credentials (SUPABASE_DB_URL + SUPABASE_SERVICE_ROLE_KEY).
-- Browser clients using the public anon key are denied all direct table and bucket access.

BEGIN;

ALTER TABLE screening_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_rate_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE ocr_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_metadata ENABLE ROW LEVEL SECURITY;
ALTER TABLE classification_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE validation_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE forensics_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE human_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE synthetic_registry_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;

-- Explicit deny-all policies for PostgREST anon & authenticated roles
DO $$
DECLARE
    tbl TEXT;
    tables TEXT[] := ARRAY[
        'screening_sessions',
        'users',
        'auth_sessions',
        'login_rate_limits',
        'ocr_results',
        'document_metadata',
        'classification_results',
        'validation_results',
        'forensics_results',
        'risk_results',
        'human_reviews',
        'registry_results',
        'synthetic_registry_records',
        'audit_events'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP POLICY IF EXISTS deny_anon_all ON %I', tbl);
        EXECUTE format('CREATE POLICY deny_anon_all ON %I FOR ALL TO anon, authenticated USING (false) WITH CHECK (false)', tbl);
    END LOOP;
END $$;

-- Private Supabase Storage buckets (free-plan eligible, non-public, 10 MiB max, JPG/PNG only)
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    ('pramaanlens-evidence', 'pramaanlens-evidence', FALSE, 10485760, ARRAY['image/jpeg', 'image/png']),
    ('pramaanlens-forensics', 'pramaanlens-forensics', FALSE, 10485760, ARRAY['image/png'])
ON CONFLICT (id) DO UPDATE SET
    public = FALSE,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- Deny all direct browser/anon/authenticated access to private evidence & forensics buckets
DO $$
BEGIN
    DROP POLICY IF EXISTS pramaanlens_deny_public_objects ON storage.objects;
    CREATE POLICY pramaanlens_deny_public_objects
        ON storage.objects
        FOR ALL
        TO anon, authenticated
        USING (bucket_id NOT IN ('pramaanlens-evidence', 'pramaanlens-forensics'))
        WITH CHECK (bucket_id NOT IN ('pramaanlens-evidence', 'pramaanlens-forensics'));
EXCEPTION
    WHEN insufficient_privilege THEN
        RAISE NOTICE 'Skipping storage.objects policy creation (managed by Supabase Storage private bucket defaults or Dashboard SQL Editor).';
END $$;

COMMIT;

-- Disposable historical LAB only. Before execution, verify the original campaign's
-- source SHA, restart receipt and PostgreSQL volume identity independently.
-- No data writes, starts, role changes or application traffic. No raw payloads.
-- Run through the project-owned read-only witness context with psql -X -qAt
-- and ON_ERROR_STOP=1. A successful psql exit alone is not a PASS.
-- The output must be two matching JSON rows, original (4) and comparison (3).
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';

WITH expected_run(role, run_id, incident_id) AS (
    VALUES
        ('original', 'RUN-C8E424DE1D38BF1D', 'INC-CI-INGEST-4e1d378eb4a39d70c0fa1472d01ced28'),
        ('comparison', 'RUN-FD51D85AC7BB5F4B', 'INC-CI-INGEST-8d0d7701b0e01660a74c26d88b535d25')
), expected_evidence(role, evidence_id, payload_hash) AS (
    VALUES
        ('original', 'EVD-4B58E96FE8A3FAA0', '21de420ce5b69ed4ce77c91dd8a6834261c6c7854a72eb455afd8ed77b6d72cc'),
        ('original', 'EVD-5F2C6A0907DFEF04', 'b44e1680c6dfa1cce54d3ae28a14d1229e2e79f4f5cc26ad35e7b5e229819de7'),
        ('original', 'EVD-804D4DD99E1601CD', '89f21627768d85e5e863acd1b61ed1b4cb00903f464b24b4cbb2c6f5b83e5431'),
        ('original', 'EVD-E85FB032283CEE05', '5c4daaa865675bad725a844b7510f4ad611748cb17206929c841688c23b0c339'),
        ('comparison', 'EVD-0DAD6A8DA2011AB6', '296b0d4112caf2279e6a9c67a281a390f1eea5bd6630eaa7e59161afd4b8d71f'),
        ('comparison', 'EVD-58E83D43D7049862', 'b746717197769e9c90b2ac17497fb61af37acb3cef2337320e4f727a25754c3e'),
        ('comparison', 'EVD-E81674F86386B9DC', '7412a19a9de508745facdbeb3fe821976c60930302fc55b5d371f62786cd1627')
), actual_run AS (
    SELECT x.role, r.run_id, r.incident_id
    FROM expected_run x
    JOIN aiops.runs r ON r.run_id = x.run_id AND r.incident_id = x.incident_id
    WHERE r.mode = 'DEMO' AND r.scenario_id = 'CI-INGEST'
), actual_evidence AS (
    SELECT ar.role, e.evidence_id, e.payload_hash
    FROM actual_run ar
    JOIN aiops.evidence e ON e.provenance->>'run_id' = ar.run_id
    WHERE e.source = 'v3-synthetic-ingestion'
      AND e.provenance->'synthetic' = 'true'::jsonb
), match_status AS (
    SELECT r.role, r.run_id, r.incident_id,
           (SELECT count(*) FROM expected_evidence e WHERE e.role = r.role) AS expected_count,
           (SELECT count(*) FROM actual_evidence a WHERE a.role = r.role) AS observed_count,
           (SELECT count(*) FROM expected_evidence e JOIN actual_evidence a
              USING (role, evidence_id, payload_hash) WHERE e.role = r.role) AS matching_count,
           EXISTS (SELECT 1 FROM actual_run a WHERE a.role = r.role) AS run_matches
    FROM expected_run r
)
SELECT jsonb_build_object(
    'role', role, 'run_id', run_id, 'incident_id', incident_id,
    'transaction_read_only', current_setting('transaction_read_only') = 'on',
    'run_matches', run_matches,
    'expected_evidence', expected_count, 'observed_evidence', observed_count,
    'matching_evidence', matching_count,
    'result', CASE WHEN current_setting('transaction_read_only') = 'on' AND run_matches
                        AND observed_count = expected_count
                        AND matching_count = expected_count THEN 'MATCH' ELSE 'MISMATCH' END)
FROM match_status
ORDER BY role DESC;
ROLLBACK;

-- This witness does not establish a Temporal-to-Core execution receipt, restore
-- success, tenant isolation, OCI qualification or action authorization.

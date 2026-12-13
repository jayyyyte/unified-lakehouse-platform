-- Isolated schema in the same source database. Synthetic demonstration rows only.
BEGIN;
CREATE SCHEMA IF NOT EXISTS jobmarket;
SET LOCAL search_path TO jobmarket;
CREATE TABLE IF NOT EXISTS companies (id bigint PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS job_postings (
  id bigint PRIMARY KEY, company_id bigint REFERENCES companies, title text NOT NULL,
  description text NOT NULL, is_open boolean NOT NULL, priority integer NOT NULL);
CREATE TABLE IF NOT EXISTS candidates (id bigint PRIMARY KEY, email text NOT NULL);
CREATE TABLE IF NOT EXISTS applications (
  id bigint PRIMARY KEY, posting_id bigint REFERENCES job_postings, candidate_id bigint REFERENCES candidates);
CREATE TABLE IF NOT EXISTS job_status_events (
  id bigint PRIMARY KEY, posting_id bigint REFERENCES job_postings, status text NOT NULL);
CREATE TABLE IF NOT EXISTS job_heartbeat (ts timestamptz NOT NULL);
INSERT INTO companies VALUES (1, 'Demo Data Lab') ON CONFLICT DO NOTHING;
INSERT INTO candidates VALUES (1, 'demo@example.invalid') ON CONFLICT DO NOTHING;
INSERT INTO job_postings VALUES
  (1,1,'Data engineer','Python Spark Kafka pipelines',true,100),
  (2,1,'Analytics engineer','SQL dashboards',true,90),
  (3,1,'Platform engineer','Container systems',true,80),
  (4,1,'Researcher','Statistics and causal inference',true,70)
ON CONFLICT DO NOTHING;
INSERT INTO applications VALUES (1,1,1) ON CONFLICT DO NOTHING;
INSERT INTO job_status_events VALUES (1,1,'open') ON CONFLICT DO NOTHING;
ALTER TABLE job_postings REPLICA IDENTITY FULL;
COMMIT;

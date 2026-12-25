-- Isolated schema in the same source database. Rows come from seed/load.py; synthetic only.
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
-- Added 2026-12-25 (ADR 0012). ALTER, so that a volume created before then is upgraded in place.
ALTER TABLE companies ADD COLUMN IF NOT EXISTS industry text;
ALTER TABLE job_postings
  ADD COLUMN IF NOT EXISTS role_family text,        -- label for experiments, never embedded
  ADD COLUMN IF NOT EXISTS seniority text,
  ADD COLUMN IF NOT EXISTS location text,
  ADD COLUMN IF NOT EXISTS salary_min integer,
  ADD COLUMN IF NOT EXISTS salary_max integer,
  ADD COLUMN IF NOT EXISTS deadline timestamptz;    -- passing it changes no row, so CDC emits nothing
ALTER TABLE job_postings REPLICA IDENTITY FULL;
COMMIT;

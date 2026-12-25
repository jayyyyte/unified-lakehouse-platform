{#- One row per posting. Whether it is still valid also depends on the clock, and this table is
    only rebuilt now and then, so `deadline` is exposed and compared when a query runs. -#}
{{ config(materialized='table') }}
select j.id as posting_id, j.title, j.description, c.name as company_name,
       j.is_open, j.deadline, j.priority, j.role_family, j.seniority, j.location,
       j.salary_min, j.salary_max, greatest(j._src_ts, c._src_ts) as _src_ts,
       greatest(j._ingest_ts, c._ingest_ts) as _ingest_ts
from {{ ref('silver__job_postings') }} j
join {{ ref('silver__companies') }} c on j.company_id = c.id
where not j._is_deleted and not c._is_deleted

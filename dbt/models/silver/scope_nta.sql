-- The project scope (ADR 0009): one row per configured 2020 NTA. A stable surface (ADR 0010).
select
    nta_code,
    nta_name,
    borough_name,
    geometry::geometry(MultiPolygon, 4326) as geometry,
    source_id,
    fetched_at
from {{ source('silver', 'nta_2020') }}
where nta_code in ({{ scope_nta_codes_sql() }})

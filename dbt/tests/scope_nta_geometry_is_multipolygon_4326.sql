-- Fails with every scope_nta row whose geometry is not a valid MultiPolygon in SRID 4326.
select nta_code, geometrytype(geometry) as geometry_type, st_srid(geometry) as srid
from {{ ref('scope_nta') }}
where geometrytype(geometry) <> 'MULTIPOLYGON'
   or st_srid(geometry) <> 4326
   or not st_isvalid(geometry)

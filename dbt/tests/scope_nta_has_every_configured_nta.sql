-- Fails with one row per configured scope NTA that is missing from scope_nta.
select expected.nta_code
from unnest(array[{{ scope_nta_codes_sql() }}]::text[]) as expected(nta_code)
left join {{ ref('scope_nta') }} as actual using (nta_code)
where actual.nta_code is null

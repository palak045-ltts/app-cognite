with tmp as (
  select distinct SelectList3 from `XOM:ACONEX`.ALL_LIST t
)
select
  'sp_inst_unity_surf_poc' as space,
  concat("file_category_", lower(substring(SelectList3, 1, 1))) as externalId,
  substring(SelectList3, 1, 1) as code,
  SelectList3 as name
from tmp
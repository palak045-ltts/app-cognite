select
  m.space,
  m.externalId,
  node_reference(
    "sp_inst_unity_surf_poc",
    concat("file_category_", lower(substring(SelectList3, 1, 1)))
  ) as category
from cdf_nodes("sp_dm_surf_poc", "AconexFile", "v1") as m
inner join `XOM:ACONEX`.ALL_LIST t
on t.key = m.DocumentId
where m.space = "sp_inst_unity_surf_poc"
select
  concat('WMT:', cast(`WMT_TAG_NAME` as STRING)) as externalId,
  node_reference('{{ instanceSpace }}', concat('ast_', cast(`WMT_TAG_ID` as INT))) as asset
from
  `{{ rawSourceDatabase }}`.`dump`
where
  isnotnull(`WMT_TAG_NAME`)
  and cast(`WMT_CATEGORY_ID` as INT) != 1157

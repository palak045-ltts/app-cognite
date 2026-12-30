-- The source data has duplicates this filters them out.
with unique_workitem as (
  select
    *,
    row_number() over (partition by `sourceId` order by `sourceId`) as rn
  from
    `{{ rawSourceDatabase }}`.`workitem`
)
select
  cast(`sourceId` as STRING) as externalId,
  cast(`assetExternalIds` as STRING) as sourceId,
  cast(coalesce(`WORKORDER_TASKNAME`, `WORKORDER_ITEMINFO`) as STRING) as name,
  cast(`WORKORDER_STATUS` as STRING) as status,
  array_distinct(
    filter(
      concat(
        array(cast(`WORKORDER_ITEMNAME` as STRING)),
        regexp_extract_all(
          concat_ws(
            ' ',
            coalesce(`WORKORDER_ITEMNAME`, ''),
            coalesce(`WORKORDER_TASKNAME`, ''),
            coalesce(`WORKORDER_ITEMINFO`, '')
          ),
          '[0-9]{2,3}-[A-Z]{1,6}-[0-9]{2,5}[A-Z0-9]*(?:-[A-Z0-9]+)*',
          0
        )
      ),
      x -> x is not null and x != '' and x != 'VAL'
    )
  ) as sysTagsFound,
  'SAP Operations' as sourceContext,
  cast(
    concat_ws(
      ' - ',
      `WORKORDER_NUMBER`,
      `WORKORDER_ITEMTAGHIGHCRITICAL`,
      `WORKORDER_ITEMINFO`
    ) as STRING
  ) as description
from
  unique_workitem
where
  isnotnull(`sourceId`) and
  rn = 1
  
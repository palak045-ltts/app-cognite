--
-- Report to calculate percentage of tags identified in files that are linked to existing assets
--

SELECT
  CONCAT(lower(dm_file.externalId), '_', COALESCE(lower(tag), 'no_tags')) AS key,
  -- dm_file.name AS Name,
  dm_file.sourceId AS Name,
  dm_file.sourceId AS SourceId,
  'Files' AS SourceName,
  '{{ org_prefix_cap }}' AS sysSite,
  dm_file.sysUnit AS sysUnit,
  dm_file.fileCategory AS SourceRecordCategory,
  'Asset Link' as TagCategory,
  tag AS TagInSource,
  CASE 
    WHEN array_contains(dm_file.sysTagsLinked, tag) THEN tag
    ELSE NULL
  END AS TagLinked
FROM
  cdf_data_models(
    "{{ schemaSpace }}",
    "{{ org_prefix_cap }}ProcessIndustries",
    "{{ datamodelVersion }}",
    "{{ org_prefix_cap }}File"
  ) dm_file
LEFT JOIN
  cdf_data_models(
    "cdf_cdm",
    "CogniteCore",
    "v1",
    "CogniteSourceSystem"
  ) dm_source
ON
  dm_file.source.externalId = dm_source.externalId
LATERAL VIEW explode(
  CASE 
    WHEN size(dm_file.sysTagsFound) > 0 THEN dm_file.sysTagsFound
    ELSE ARRAY(NULL)
  END
) exploded_tags AS tag
WHERE
  dm_file.sourceId IS NOT NULL

-- Updated report to generate report lines for DWG diagram annotation based on
-- baseline and files and doc tags found during annotation

SELECT
  CONCAT('dwg_', COALESCE('Cogtoso', ''), '_', COALESCE('1', ''), '_', COALESCE(base.startNode, ''), '_', COALESCE(base.text, '')) AS key,
  base.startNode AS Name,
  '1' AS sysUnit,
  '{{ org_prefix_cap }}' AS sysSite,
  'Files' AS SourceName,
  base.startNode AS SourceId,
  CASE 
    WHEN base.category = 'CogtosoAsset' THEN 'Asset Annotation'
    ELSE base.category
  END AS TagCategory,
  base.startSourceId AS SourceRecordCategory,
  base.text AS TagInSource,
  CASE 
    WHEN docs.startNode IS NOT NULL OR tags.startNode IS NOT NULL 
         THEN base.text
    ELSE NULL
  END AS TagLinked
FROM {{ annotation_db }}.{{ annotation_patterns_tbl }} AS base
LEFT OUTER JOIN {{ annotation_db }}.{{ annotation_docs_tbl }} AS docs
  ON base.startNode = docs.startNode AND STARTSWITH(docs.startNodeText, base.text)

LEFT OUTER JOIN {{ annotation_db }}.{{ annotation_tags_tbl}} AS tags
  ON base.startNode = tags.startNode AND tags.startNodeText = base.text

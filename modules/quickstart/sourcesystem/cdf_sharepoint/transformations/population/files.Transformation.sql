select
    existing_files.externalId as externalId,
    files.name,
    files.description as description,
    files.name AS sourceId,
    'Files' as sourceContext,
    files.mime_type as mimeType,
    array('DetectInDiagrams', 'ToAnnotate') as tags,
    array(regexp_replace(files.name, '\\.[^.]+$', '')) as aliases
from `{{ rawSourceDatabase }}`.`files_metadata` as files
inner join cdf_data_models("cdf_cdm", "CogniteCore", "v1", "CogniteFile") as existing_files
    on files.name = existing_files.name
where
    isnotnull(files.mime_type)
    and files.mime_type = 'application/pdf'

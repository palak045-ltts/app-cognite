-- Root Asset Transformation
-- This is a starting point for populating your root asset in the data model.
-- Modify this SQL to match your data source and asset hierarchy.

SELECT
    -- Replace with your actual root asset external ID
    '<YOUR_ROOT_ASSET_EXTERNAL_ID>' AS externalId,
    
    -- Replace with your root asset name
    '<YOUR_ROOT_ASSET_NAME>' AS name,
    
    -- Optional: Add description
    'Root asset for your organization' AS description
    
-- Example: If loading from RAW table, uncomment and modify:
-- FROM `{{ rawSourceDatabase }}`.`your_table`
-- WHERE is_root = true

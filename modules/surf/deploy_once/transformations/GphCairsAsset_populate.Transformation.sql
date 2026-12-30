WITH base as (
  SELECT
    'sp_inst_unity_surf_poc' as space,
    external_id as externalId,
    coalesce(`SubSystem Types`, `System Types`, `Process Unit Type Name`, key) as name,
    coalesce(`SubSystem Types`, `System Types`, `Process Unit Type Name`) as description,
    case
  		when length(parent) > 0 then parent
  	end as parent,
    null as EquipmentTagSAP,
    array() as aliases
  FROM `XOM:GPH_SURF`.`VERSION_1.0.8`
    WHERE key in ('Unity', 'Unity:Surf') or startswith(key, 'Unity:Surf')
  
  UNION
  
  SELECT
    'sp_inst_unity_surf_poc' as space,
    array_join(array('Unity:Surf', gph, `Dropdown 1`, `Dropdown 2`, `Dropdown 3`, `Dropdown 4`), ':') as externalId,
    array_join(array(`Dropdown 1`, `Dropdown 2`, `Dropdown 3`, `Dropdown 4`), ' / ') as name,
    `Equipment Description (current SAP)` as description,
    concat('Unity:Surf:', gph) as parent,
    `Equipment Tag (current SAP)` as EquipmentTagSAP,
    array(regexp_replace(`Equipment Tag (current SAP)`, "^[A-Z]+-", '')) as aliases
  FROM `XOM:GPH_SURF`.CAIRS_CLASSIFICATION_D1_TO_D3
),
numbered as (
  SELECT
    uuid() as id,
    b.*
  FROM base b
)
SELECT
  n.space,
  concat("gph_cairs_", n.id) as externalId,
  n.name,
  n.description,
  n.EquipmentTagSAP,
  n.aliases,
  case
  	when length(p.id) > 0 then node_reference(p.space, concat("gph_cairs_", p.id))
  end as parent
FROM numbered n
LEFT JOIN numbered p
ON n.parent = p.externalId
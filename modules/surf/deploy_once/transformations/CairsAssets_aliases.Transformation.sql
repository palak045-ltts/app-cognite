with tmp as (
  select
  	space,
  	externalId,
  	name,
  	-- parent,
  	equipment_tag,
  	aliases,
  	(count(externalId) over (partition by name, root) > 1) as duplicate
  from cdf_nodes("sp_dm_surf_poc", "CairsAsset", "v1")
  WHERE space = "sp_inst_unity_surf_poc"
  
)
select
  space,
  externalId,
  case
  when duplicate then concat(
  	name,
  	" (",
    replace(
    	regexp_extract(externalId, "^([^:]+):(.*):([^:]+)$", 2),
    	":",
    	" / "
    ),
  	")"
  )
  else name
  end as name,
  filter(array(equipment_tag, name), x -> isnotnull(x)) as aliases
from tmp

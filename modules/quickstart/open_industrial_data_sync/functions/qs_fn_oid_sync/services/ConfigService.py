import os

import yaml
from cognite.client import CogniteClient

from utils.DataStructures import OIDConfig


def _extraction_pipeline_external_id() -> str:
    return os.environ.get("EXTRACTION_PIPELINE_EXTERNAL_ID", "qs_ep_oid_sync")


def load_config_parameters(client: CogniteClient, oid_client_secret: str) -> OIDConfig:
    """
    Load configuration parameters from extraction pipeline configuration
    
    Args:
        client: CogniteClient for accessing extraction pipeline config
        oid_client_secret: Secret for Open Industrial Data access (from CDF secrets)
        
    Returns:
        OIDConfig: Configuration object
    """
    pipeline_ext_id = _extraction_pipeline_external_id()
    try:
        # Retrieve extraction pipeline configuration from CDF
        pipeline_config = client.extraction_pipelines.config.retrieve(pipeline_ext_id)
        
        if pipeline_config is None or pipeline_config.config is None:
            print("Warning: Extraction pipeline config not found, using defaults")
            config_data = {}
        else:
            # Parse the YAML config string (similar to file annotation pattern)
            config_data = yaml.safe_load(pipeline_config.config)
            if not isinstance(config_data, dict):
                print("Warning: Invalid config format, using defaults")
                config_data = {}
        
        # Extract nested configuration sections
        oid_connection = config_data.get("oid_connection", {})
        sync_config = config_data.get("sync_configuration", {})
        time_offset = config_data.get("time_offset", {})
        logging_config = config_data.get("logging", {})
        
        return OIDConfig(
            instance_space=sync_config.get("instance_space", "springfield_instances"),
            oid_tenant_id=oid_connection.get("tenant_id", "48d5043c-cf70-4c49-881c-c638f5796997"),
            oid_client_id=oid_connection.get("client_id", "1b90ede3-271e-401b-81a0-a4d52bea3273"),
            oid_client_secret=oid_client_secret,  # From CDF secrets
            oid_cluster=oid_connection.get("cluster", "api"),
            oid_project=oid_connection.get("project", "publicdata"),
            sync_realtime_start=sync_config.get("sync_realtime_start", "15m-ago"),
            sync_random_start=sync_config.get("sync_random_start", "12w-ago"),
            sync_end=sync_config.get("sync_all_end", "168h-ago"),
            time_offset_weeks=time_offset.get("offset_weeks", 1),
            time_offset_minutes=time_offset.get("offset_minutes", 10),
            log_level=logging_config.get("log_level", "INFO"),
            reset_backfill=sync_config.get("reset_backfill", False),
            timeseries_view_space=sync_config.get("timeseries_view_space", "sp_enterprise_process_industry"),
            timeseries_view_external_id=sync_config.get("timeseries_view_external_id", "CogtosoTimeSeries"),
            timeseries_view_version=sync_config.get("timeseries_view_version", "v1.3"),
            extraction_pipeline_external_id=pipeline_ext_id,
            source_timeseries_external_id_prefix=sync_config.get(
                "source_timeseries_external_id_prefix", "VAL_"
            ),
            target_timeseries_id_mode=sync_config.get(
                "target_timeseries_id_mode", "match_name"
            ),
        )
        
    except Exception as e:
        print(f"Error loading extraction pipeline config: {e}")
        print("Using default configuration values")
        
        # Return defaults if config retrieval fails
        return OIDConfig(
            instance_space="springfield_instances",
            oid_tenant_id="48d5043c-cf70-4c49-881c-c638f5796997",
            oid_client_id="1b90ede3-271e-401b-81a0-a4d52bea3273",
            oid_client_secret=oid_client_secret,
            oid_cluster="api",
            oid_project="publicdata",
            sync_realtime_start="15m-ago",
            sync_random_start="12w-ago",
            sync_end="168h-ago",
            time_offset_weeks=1,
            time_offset_minutes=10,
            log_level="INFO",
            reset_backfill=False,
            timeseries_view_space="sp_enterprise_process_industry",
            timeseries_view_external_id="CogtosoTimeSeries",
            timeseries_view_version="v1.3",
            extraction_pipeline_external_id=pipeline_ext_id,
            source_timeseries_external_id_prefix="VAL_",
            target_timeseries_id_mode="match_name",
        )


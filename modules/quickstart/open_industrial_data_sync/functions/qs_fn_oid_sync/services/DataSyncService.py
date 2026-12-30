import random
import yaml
from datetime import timedelta
from typing import List
from cognite.client import CogniteClient, ClientConfig
from cognite.client import data_modeling as dm
from cognite.client.credentials import OAuthClientCredentials
from cognite.client.data_classes.data_modeling import (
    Node,
    NodeId,
    ViewId,
    NodeApply
)
from cognite.client.data_classes.data_modeling.query import NodeListWithCursor
from cognite.client.exceptions import CogniteAPIError

from utils.DataStructures import OIDConfig
from services.LoggerService import CompactLogger


class OIDPublicClient:
    """Manages connection to Open Industrial Data project"""
    
    def __init__(self, config: OIDConfig, logger: CompactLogger):
        self.config = config
        self.logger = logger
        self.client = self._create_client()
    
    def _create_client(self) -> CogniteClient:
        """Create authenticated client for Open Industrial Data"""
        scopes = [f"https://{self.config.oid_cluster}.cognitedata.com/.default"]
        token_url = f"https://login.microsoftonline.com/{self.config.oid_tenant_id}/oauth2/v2.0/token"
        base_url = f"https://{self.config.oid_cluster}.cognitedata.com"
        
        creds = OAuthClientCredentials(
            token_url=token_url,
            client_id=self.config.oid_client_id,
            scopes=scopes,
            client_secret=self.config.oid_client_secret
        )
        
        client_config = ClientConfig(
            client_name="OID-Reader",
            project=self.config.oid_project,
            credentials=creds,
            base_url=base_url,
            timeout=60
        )
        
        return CogniteClient(client_config)


class DataSyncService:
    """Service for synchronizing data from Open Industrial Data"""
    
    def __init__(self, target_client: CogniteClient, oid_client: OIDPublicClient, 
                 config: OIDConfig, logger: CompactLogger):
        self.target_client = target_client
        self.oid_client = oid_client
        self.config = config
        self.logger = logger
        # View ID for TimeSeries (configurable via extraction pipeline config)
        self.timeseries_view_id = ViewId(space=config.timeseries_view_space, 
                                          external_id=config.timeseries_view_external_id, 
                                          version=config.timeseries_view_version)
        # Cache for string time series to avoid repeated lookups
        self._string_ts_cache = {}
        # OID external id -> Data Model instance external id used for datapoint writes / DM APIs
        self._oid_to_target: dict[str, str] = {}
    
    def get_pi_time_series(self) -> List[str]:
        """Get all OID time series whose externalId starts with the configured prefix."""
        prefix = self.config.source_timeseries_external_id_prefix
        self.logger.info(f"Fetching OID time series list (externalId prefix: {prefix!r})...")
        
        try:
            ts_list = self.oid_client.client.time_series.list(
                limit=None,
                advanced_filter={
                    "prefix": {
                        "property": ["externalId"],
                        "value": prefix,
                    }
                },
            )
            ext_ids = ts_list.as_external_ids()
            self.logger.info(f"Found {len(ext_ids)} time series matching prefix {prefix!r}")
            return ext_ids
        except CogniteAPIError as e:
            self.logger.error(f"Failed to fetch time series: {str(e)}")
            return []
    
    def _rebuild_oid_to_target_map(self, oid_external_ids: List[str]) -> None:
        """Map OID time series external ids to target DM instance external ids for writes."""
        mode = (self.config.target_timeseries_id_mode or "match_name").lower()
        if mode == "same_as_oid":
            self._oid_to_target = {x: x for x in oid_external_ids}
            return
        if mode != "match_name":
            self.logger.warning(
                f"Unknown target_timeseries_id_mode {self.config.target_timeseries_id_mode!r}; using same_as_oid"
            )
            self._oid_to_target = {x: x for x in oid_external_ids}
            return

        vid = self.timeseries_view_id
        name_prop = [vid.space, f"{vid.external_id}/{vid.version}", "name"]
        mapping: dict[str, str] = {}
        chunk_size = 80
        for i in range(0, len(oid_external_ids), chunk_size):
            chunk = oid_external_ids[i : i + chunk_size]
            try:
                flt = dm.filters.In(property=name_prop, values=chunk)
                nodes = self.target_client.data_modeling.instances.list(
                    instance_type="node",
                    sources=vid,
                    space=self.config.instance_space,
                    filter=flt,
                    limit=-1,
                )
            except Exception as e:
                self.logger.warning(f"Data Model lookup by time series name failed: {e}")
                continue
            if not nodes:
                continue
            for node in nodes:
                props = (node.properties or {}).get(vid) or {}
                nm = props.get("name")
                if nm and nm in chunk:
                    if nm in mapping and mapping[nm] != node.external_id:
                        self.logger.warning(
                            f"Multiple DM time series share name {nm!r}; using {node.external_id!r}"
                        )
                    mapping[nm] = node.external_id
        self._oid_to_target = mapping

    def _instance_external_id_for_writes(self, oid_external_id: str) -> str | None:
        """DM / classic TS external id to use when writing datapoints for this OID series."""
        tid = self._oid_to_target.get(oid_external_id)
        if tid is not None:
            return tid
        if (self.config.target_timeseries_id_mode or "match_name").lower() == "same_as_oid":
            return oid_external_id
        return None

    def check_and_update_string_timeseries(self, external_id: str) -> bool:
        """
        Check if a time series in OID is string-based and update target if needed
        
        Args:
            external_id: Time series external ID
            
        Returns:
            True if time series is/should be string-based, False otherwise
        """
        # Check cache first
        if external_id in self._string_ts_cache:
            return self._string_ts_cache[external_id]
        
        try:
            # Check source time series in OID
            oid_ts = self.oid_client.client.time_series.retrieve(external_id=external_id)
            
            if oid_ts and oid_ts.is_string:
                self.logger.info(f"Detected string time series: {external_id}")
                
                # Update target time series to support strings
                try:
                    target_ext = self._instance_external_id_for_writes(external_id)
                    if not target_ext:
                        self.logger.warning(f"No target instance id for {external_id}, skip string TS update")
                        return False
                    target_ts = self.target_client.time_series.retrieve(external_id=target_ext)
                    
                    if target_ts and not target_ts.is_string:
                        # Update to string-based time series
                        from cognite.client.data_classes import TimeSeriesUpdate
                        self.target_client.time_series.update(
                            TimeSeriesUpdate(external_id=target_ext).is_string.set(True)
                        )
                        self.logger.info(f"✓ Updated {external_id} to support string values")
                    
                except Exception as e:
                    self.logger.warning(f"Could not update {external_id} to string: {str(e)}")
                
                self._string_ts_cache[external_id] = True
                return True
            else:
                self._string_ts_cache[external_id] = False
                return False
                
        except Exception as e:
            self.logger.warning(f"Could not check string status for {external_id}: {str(e)}")
            self._string_ts_cache[external_id] = False
            return False
    
    def get_unbackfilled_time_series(self, all_ts_ids: List[str]) -> List[str]:
        """Get time series that haven't been fully backfilled yet (no 'oid_backfilled' tag in Data Model)"""
        try:
            node_ids: List[NodeId] = []
            for ts_id in all_ts_ids:
                t = self._instance_external_id_for_writes(ts_id)
                if t:
                    node_ids.append(NodeId(space=self.config.instance_space, external_id=t))
            
            if not node_ids:
                return all_ts_ids
            
            ts_nodes = self.target_client.data_modeling.instances.retrieve_nodes(
                nodes=node_ids, 
                sources=self.timeseries_view_id
            )
            
            # DM instance external ids that are already backfilled
            backfilled_target_ids = set()
            for node in ts_nodes:
                if node and node.properties and self.timeseries_view_id in node.properties:
                    tags = node.properties[self.timeseries_view_id].get("tags", [])
                    if tags and "oid_backfilled" in tags:
                        backfilled_target_ids.add(node.external_id)
            
            unbackfilled = []
            for ts_id in all_ts_ids:
                t = self._instance_external_id_for_writes(ts_id)
                if t and t not in backfilled_target_ids:
                    unbackfilled.append(ts_id)
            
            return unbackfilled
            
        except Exception as e:
            self.logger.warning(f"Error checking backfill status, using all: {str(e)}")
            return all_ts_ids
    
    def mark_as_backfilled(self, external_id: str):
        """Mark a time series as fully backfilled using Data Model tags (similar to file annotation pattern)"""
        try:
            target_ext = self._instance_external_id_for_writes(external_id)
            if not target_ext:
                self.logger.warning(f"No target instance id for {external_id}, cannot mark as backfilled")
                return
            # Retrieve the time series node from Data Model
            node_id = NodeId(space=self.config.instance_space, external_id=target_ext)
            result = self.target_client.data_modeling.instances.retrieve_nodes(
                nodes=node_id, sources=self.timeseries_view_id
            )
            
            # Handle the result - could be a single Node or a NodeList
            if not result:
                self.logger.warning(f"No time series node found for {external_id}, cannot mark as backfilled")
                return
            
            # If result is a list/NodeList, get the first item
            ts_node = result if isinstance(result, Node) else (result[0] if len(result) > 0 else None)
            
            if not ts_node:
                self.logger.warning(f"Time series node {external_id} is empty, cannot mark as backfilled")
                return
            
            # Convert to writable node and update tags
            node_apply: NodeApply = ts_node.as_write()
            node_apply.existing_version = None
            
            # Get current tags from the node properties
            if not node_apply.sources or len(node_apply.sources) == 0:
                self.logger.warning(f"No sources found for {external_id}, cannot mark as backfilled")
                return
                
            tags_property: list[str] = node_apply.sources[0].properties.get("tags", [])
            
            # Ensure tags_property is a list
            if tags_property is None:
                tags_property = []
            
            # Add 'oid_backfilled' tag if not already present
            if "oid_backfilled" not in tags_property:
                tags_property.append("oid_backfilled")
                node_apply.sources[0].properties["tags"] = tags_property
                
                # Apply the updated node to Data Model
                self.target_client.data_modeling.instances.apply(
                    nodes=node_apply,
                    replace=False
                )
                self.logger.info(f"✓ Marked {external_id} as backfilled")
            else:
                self.logger.info(f"{external_id} already marked as backfilled")
                
        except Exception as e:
            import traceback
            self.logger.warning(f"Could not mark {external_id} as backfilled: {str(e)}")
            self.logger.warning(f"Traceback: {traceback.format_exc()}")
    
    def reset_backfill_tags(self, all_ts_ids: List[str]):
        """Remove 'oid_backfilled' tag from all time series to restart backfill process"""
        try:
            self.logger.info("=" * 50)
            self.logger.info("RESET BACKFILL: Removing all 'oid_backfilled' tags")
            self.logger.info("=" * 50)
            
            node_ids: List[NodeId] = []
            for ts_id in all_ts_ids:
                t = self._instance_external_id_for_writes(ts_id)
                if t:
                    node_ids.append(NodeId(space=self.config.instance_space, external_id=t))
            
            if not node_ids:
                self.logger.info("No resolvable time series nodes for reset")
                return
            
            ts_nodes = self.target_client.data_modeling.instances.retrieve_nodes(
                nodes=node_ids, 
                sources=self.timeseries_view_id
            )
            
            # Find nodes with oid_backfilled tag
            nodes_to_update = []
            for node in ts_nodes:
                if node and node.properties and self.timeseries_view_id in node.properties:
                    tags = node.properties[self.timeseries_view_id].get("tags", [])
                    if tags and "oid_backfilled" in tags:
                        # Convert to writable node and remove the tag
                        node_apply: NodeApply = node.as_write()
                        node_apply.existing_version = None
                        
                        # Remove oid_backfilled tag but keep all others
                        updated_tags = [tag for tag in tags if tag != "oid_backfilled"]
                        node_apply.sources[0].properties["tags"] = updated_tags
                        nodes_to_update.append(node_apply)
            
            if nodes_to_update:
                self.logger.info(f"Removing 'oid_backfilled' tag from {len(nodes_to_update)} time series")
                # Apply updates in batches of 100 to avoid overwhelming the API
                batch_size = 100
                for i in range(0, len(nodes_to_update), batch_size):
                    batch = nodes_to_update[i:i+batch_size]
                    self.target_client.data_modeling.instances.apply(
                        nodes=batch,
                        replace=False
                    )
                self.logger.info(f"✓ Reset complete - {len(nodes_to_update)} time series ready for backfill")
            else:
                self.logger.info("No time series had 'oid_backfilled' tag - nothing to reset")
            
        except Exception as e:
            import traceback
            self.logger.warning(f"Error resetting backfill tags: {str(e)}")
            self.logger.warning(f"Traceback: {traceback.format_exc()}")
    
    def update_config_reset_backfill(self):
        """Update extraction pipeline config to set reset_backfill back to false"""
        try:
            from cognite.client.data_classes import ExtractionPipelineConfig
            
            # Retrieve current config
            ext_id = self.config.extraction_pipeline_external_id
            pipeline_config = self.target_client.extraction_pipelines.config.retrieve(ext_id)
            
            if pipeline_config and pipeline_config.config:
                # Parse the YAML config
                config_data = yaml.safe_load(pipeline_config.config)
                
                # Update reset_backfill to false
                if "sync_configuration" in config_data:
                    config_data["sync_configuration"]["reset_backfill"] = False
                    
                    # Convert back to YAML string
                    updated_config_str = yaml.dump(config_data, default_flow_style=False, sort_keys=False)
                    
                    # Create new config object and update
                    new_config = ExtractionPipelineConfig(
                        external_id=ext_id,
                        config=updated_config_str
                    )
                    self.target_client.extraction_pipelines.config.create(new_config)
                    
                    self.logger.info("✓ Updated config: reset_backfill set to false")
                else:
                    self.logger.warning("Could not find sync_configuration in config")
            else:
                self.logger.warning("Could not retrieve extraction pipeline config")
                
        except Exception as e:
            self.logger.warning(f"Error updating config: {str(e)}")
    
    def sync_time_series_data(self, external_ids: List[str], start_time: str, 
                             description: str = "", end_time: str = None) -> int:
        """
        Sync data from OID to target project
        
        Args:
            external_ids: List of time series external IDs
            start_time: Start time for data retrieval (e.g., "15m-ago")
            description: Description for logging
            end_time: Optional end time (if None, uses "now" for OID boundary)
            
        Returns:
            Total datapoints inserted
        """
        if not external_ids:
            self.logger.warning("No time series to sync")
            return 0
        
        # For real-time sync: OID has ~168h publication delay
        # So "15m-ago" in real-time means we fetch from "168h15m-ago" to "168h-ago" in OID
        # This gets the most recent 15 minutes of available data
        if end_time is None:
            # Compute the OID-adjusted time range
            # Extract minutes from start_time (e.g., "15m-ago" -> 15)
            if "m-ago" in start_time:
                minutes = int(start_time.split("m-ago")[0])
                # Fetch from (168h + minutes) ago to 168h ago
                oid_start = f"{168 * 60 + minutes}m-ago"
                oid_end = self.config.sync_end  # "168h-ago"
            elif "h-ago" in start_time:
                hours = int(start_time.split("h-ago")[0])
                # Fetch from (168 + hours) ago to 168h ago
                oid_start = f"{168 + hours}h-ago"
                oid_end = self.config.sync_end
            else:
                # Fallback: use as-is
                oid_start = start_time
                oid_end = self.config.sync_end
        else:
            # Backfill mode: use provided times directly
            oid_start = start_time
            oid_end = end_time
        
        # Log message (clearer for real-time sync)
        if description == "real-time":
            self.logger.info(f"Fetching {start_time} of data for {len(external_ids)} time series (OID range: {oid_start} to {oid_end})")
        else:
            desc = f" ({description})" if description else ""
            ts_desc = f"{len(external_ids)} time series" if len(external_ids) > 1 else f"{external_ids[0]}"
            self.logger.info(f"Syncing {ts_desc} from {oid_start} to {oid_end}{desc}")
        
        try:
            # Get data from OID (publication delayed one week for business reasons)
            dps_list = self.oid_client.client.time_series.data.retrieve(
                external_id=external_ids,
                start=oid_start,
                end=oid_end
            )
            
            # Count total datapoints
            total_dps = sum(len(dps) for dps in dps_list)
            
            if total_dps == 0:
                self.logger.warning(f"No datapoints for period {start_time}")
                return 0
            
            desc_short = f"{external_ids[0]}" if len(external_ids) == 1 else "multiple IDs"
            self.logger.info(f"Inserting {total_dps:,} data points from {start_time} for {desc_short}")
            
            # Calculate time offset (1 week + 10 minutes) - matching original function
            offset_ms = (
                timedelta(weeks=self.config.time_offset_weeks).total_seconds() * 1000 +
                self.config.time_offset_minutes * 60 * 1000
            )
            
            # Prepare datapoints with time offset to simulate real-time
            datapoints_to_insert = []
            for dps in dps_list:
                if len(dps) > 0:
                    write_ext = self._instance_external_id_for_writes(dps.external_id)
                    if not write_ext:
                        continue
                    # Check if any values are non-numeric
                    has_string_values = any(
                        not isinstance(dp.value, (int, float)) or dp.value is None
                        for dp in dps
                    )
                    
                    # If we have string values, check and update time series configuration
                    if has_string_values:
                        is_string_ts = self.check_and_update_string_timeseries(dps.external_id)
                        
                        if is_string_ts:
                            # Insert all values (string and numeric) for string time series
                            all_dps = [
                                {
                                    "timestamp": dp.timestamp + offset_ms,
                                    "value": dp.value
                                }
                                for dp in dps
                            ]
                            datapoints_to_insert.append({
                                "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                                "datapoints": all_dps
                            })
                        else:
                            # Filter to only numeric values for numeric time series
                            numeric_dps = [
                                {
                                    "timestamp": dp.timestamp + offset_ms,
                                    "value": dp.value
                                }
                                for dp in dps
                                if isinstance(dp.value, (int, float)) and dp.value is not None
                            ]
                            if numeric_dps:
                                datapoints_to_insert.append({
                                    "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                                    "datapoints": numeric_dps
                                })
                    else:
                        # All values are numeric, proceed as normal
                        datapoints_to_insert.append({
                            "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                            "datapoints": [
                                {
                                    "timestamp": dp.timestamp + offset_ms,
                                    "value": dp.value
                                }
                                for dp in dps
                            ]
                        })
            
            # Insert datapoints
            if not datapoints_to_insert:
                self.logger.warning("No datapoints to insert (missing DM instance mapping?)")
                return 0
            self.target_client.time_series.data.insert_multiple(datapoints=datapoints_to_insert)
            
            self.logger.info(f"✓ Inserted {total_dps:,} datapoints")
            self.logger.update_stats(ts_synced=len(external_ids), dps_inserted=total_dps)
            
            return total_dps
            
        except CogniteAPIError as e:
            self.logger.error(f"API error during sync: {str(e)}")
            return 0
        except Exception as e:
            self.logger.error(f"Unexpected error during sync: {str(e)}")
            return 0
    
    def sync_time_series_data_batched(self, external_ids: List[str], start_time: str, 
                                       end_time: str = None, batch_weeks: int = 1, 
                                       description: str = "", mark_complete: bool = False) -> int:
        """
        Sync data in weekly batches to avoid memory issues with large backfills
        
        Args:
            external_ids: List of time series external IDs
            start_time: Start time (e.g., "12w-ago")
            end_time: End time (e.g., "169h-ago"), defaults to config.sync_end
            batch_weeks: Number of weeks to fetch per batch (default: 1)
            description: Description for logging
            mark_complete: If True, mark time series as backfilled when done
            
        Returns:
            Total number of datapoints inserted
        """
        from datetime import datetime, timedelta
        
        if end_time is None:
            end_time = self.config.sync_end
        
        # Parse start time to get total weeks
        if "w-ago" in start_time:
            total_weeks = int(start_time.split("w")[0])
        else:
            # If not weeks, just use regular sync
            return self.sync_time_series_data(external_ids, start_time, description)
        
        # Parse end time to get target end point (in weeks)
        if "w-ago" in end_time:
            end_weeks = int(end_time.split("w")[0])
        elif "h-ago" in end_time:
            end_weeks = int(end_time.split("h")[0]) // (7 * 24)
        else:
            end_weeks = 0
        
        total_inserted = 0
        
        # Fetch data in weekly batches from oldest to newest
        for week_start in range(total_weeks, end_weeks, -batch_weeks):
            week_end = max(week_start - batch_weeks, end_weeks)
            
            batch_start = f"{week_start}w-ago"
            batch_end = f"{week_end}w-ago" if week_end > 0 else end_time
            
            self.logger.info(f"Fetching batch: {batch_start} to {batch_end}")
            
            try:
                dps_list = self.oid_client.client.time_series.data.retrieve(
                    external_id=external_ids,
                    start=batch_start,
                    end=batch_end
                )
                
                total_dps = sum(len(dps) for dps in dps_list)
                
                if total_dps == 0:
                    continue
                
                self.logger.info(f"Processing {total_dps:,} data points from batch")
                
                # Calculate time offset
                offset_ms = (
                    timedelta(weeks=self.config.time_offset_weeks).total_seconds() * 1000 +
                    self.config.time_offset_minutes * 60 * 1000
                )
                
                # Prepare datapoints with time offset (EXACT same format as real-time sync)
                datapoints_to_insert = []
                for dps in dps_list:
                    if len(dps) > 0:
                        write_ext = self._instance_external_id_for_writes(dps.external_id)
                        if not write_ext:
                            continue
                        # Check if any values are non-numeric
                        has_string_values = any(
                            not isinstance(dp.value, (int, float)) or dp.value is None
                            for dp in dps
                        )
                        
                        # If we have string values, check and update time series configuration
                        if has_string_values:
                            is_string_ts = self.check_and_update_string_timeseries(dps.external_id)
                            
                            if is_string_ts:
                                # Insert all values (string and numeric) for string time series
                                all_dps = [
                                    {
                                        "timestamp": dp.timestamp + offset_ms,
                                        "value": dp.value
                                    }
                                    for dp in dps
                                ]
                                datapoints_to_insert.append({
                                    "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                                    "datapoints": all_dps
                                })
                            else:
                                # Filter to only numeric values for numeric time series
                                numeric_dps = [
                                    {
                                        "timestamp": dp.timestamp + offset_ms,
                                        "value": dp.value
                                    }
                                    for dp in dps
                                    if isinstance(dp.value, (int, float)) and dp.value is not None
                                ]
                                if numeric_dps:
                                    datapoints_to_insert.append({
                                        "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                                        "datapoints": numeric_dps
                                    })
                        else:
                            # All values are numeric, proceed as normal
                            datapoints_to_insert.append({
                                "instance_id": NodeId(self.config.instance_space, external_id=write_ext),
                                "datapoints": [
                                    {
                                        "timestamp": dp.timestamp + offset_ms,
                                        "value": dp.value
                                    }
                                    for dp in dps
                                ]
                            })
                
                # Insert to target project
                if datapoints_to_insert:
                    self.target_client.time_series.data.insert_multiple(datapoints=datapoints_to_insert)
                    total_inserted += total_dps
                    self.logger.update_stats(ts_synced=len(external_ids), dps_inserted=total_dps)
                
            except Exception as e:
                self.logger.warning(f"Error fetching batch {batch_start} to {batch_end}: {str(e)}")
                continue
        
        # Always mark as backfilled if requested (even if no data found)
        # This prevents repeatedly attempting to backfill empty time series
        if mark_complete and len(external_ids) == 1:
            if total_inserted > 0:
                self.logger.info(f"✓ Inserted {total_inserted:,} datapoints in batches")
            else:
                self.logger.info(f"No historical data found for {external_ids[0]}, marking as complete")
            self.mark_as_backfilled(external_ids[0])
        
        return total_inserted
    
    def run_full_sync(self):
        """Run complete data synchronization with smart backfill to avoid duplicates"""
        self.logger.info("=" * 50)
        self.logger.info("Starting Open Industrial Data Sync")
        self.logger.info("=" * 50)
        
        # Get all OID source time series (by configured externalId prefix)
        ts_ext_ids = self.get_pi_time_series()
        
        if not ts_ext_ids:
            self.logger.error(
                "No time series found for the configured prefix "
                f"{self.config.source_timeseries_external_id_prefix!r}; aborting"
            )
            return
        
        self._rebuild_oid_to_target_map(ts_ext_ids)
        n_oid = len(ts_ext_ids)
        ts_ext_ids = [x for x in ts_ext_ids if x in self._oid_to_target]
        if len(ts_ext_ids) < n_oid:
            self.logger.warning(
                f"{n_oid - len(ts_ext_ids)} OID series have no Data Model time series with "
                "matching name; they are skipped. Set target_timeseries_id_mode: same_as_oid "
                "if your transformation uses OID ids as instance externalId."
            )
        if not ts_ext_ids:
            self.logger.error(
                "No OID time series could be matched to Data Model nodes; aborting"
            )
            return
        
        # Check if backfill reset is requested
        if self.config.reset_backfill:
            self.reset_backfill_tags(ts_ext_ids)
            self.update_config_reset_backfill()
            self.logger.info("=" * 50)
        
        # Sync all time series with recent data (last 15 minutes)
        # This provides "real-time" data updates matching the schedule frequency
        self.logger.info(f"Syncing recent data ({self.config.sync_realtime_start}) for all {len(ts_ext_ids)} time series")
        self.sync_time_series_data(
            ts_ext_ids,
            self.config.sync_realtime_start,  # e.g., "15m-ago" for 10-min schedule
            description="real-time"
        )
        
        # Smart backfill: Only backfill time series that haven't been fully backfilled yet
        # This avoids re-syncing the same data repeatedly
        unbackfilled = self.get_unbackfilled_time_series(ts_ext_ids)
        
        if not unbackfilled:
            # All time series are backfilled - just maintain recent data
            self.logger.info("✓ All time series fully backfilled, maintaining recent data only")
        else:
            # Pick one random time series from those that need backfill
            random_ts = random.choice(unbackfilled)
            
            # Check if the time series Data Model node exists before backfilling
            # Datapoints can be written using instance_id if the node exists
            try:
                target_ext = self._instance_external_id_for_writes(random_ts)
                if not target_ext:
                    self.logger.info(f"Skipping {random_ts}: no target instance id ({len(unbackfilled)} remaining)")
                    self.mark_as_backfilled(random_ts)
                    return
                node_id = NodeId(space=self.config.instance_space, external_id=target_ext)
                result = self.target_client.data_modeling.instances.retrieve_nodes(
                    nodes=node_id, 
                    sources=self.timeseries_view_id
                )
                
                ts_node = result if isinstance(result, Node) else (result[0] if result and len(result) > 0 else None)
                
                if not ts_node:
                    self.logger.info(f"Skipping {random_ts}: no Data Model node yet ({len(unbackfilled)} remaining)")
                    self.mark_as_backfilled(random_ts)
                    return
                    
            except Exception as e:
                self.logger.info(f"Skipping {random_ts}: error checking node ({len(unbackfilled)} remaining)")
                self.mark_as_backfilled(random_ts)
                return
            
            self.logger.info(f"Random backfill: {random_ts} ({len(unbackfilled)} remaining)")
            
            # Backfill from 12w-ago to sync_realtime_start (EXCLUDES the recent window already synced)
            # This prevents duplicate data ingestion
            self.sync_time_series_data_batched(
                [random_ts],
                self.config.sync_random_start,  # "12w-ago"
                end_time=self.config.sync_realtime_start,  # e.g., "15m-ago" - stops before recent sync window
                batch_weeks=1,  # Fetch 1 week at a time to avoid memory issues
                description="backfill (no overlap)",
                mark_complete=True  # Mark as backfilled when done
            )
        
        self.logger.summary()


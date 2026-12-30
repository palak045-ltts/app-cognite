# Open Industrial Data Sync Module

## Overview

The **Open Industrial Data Sync** module is a standalone CDF Toolkit module that synchronizes time series data from Cognite's [Open Industrial Data (OID)](https://hub.cognite.com/open-industrial-data-211) project to your target CDF project. It simulates real-time data streaming by fetching historical data from OID and time-shifting it to appear current.

Since OID data has approximately a 1-week publication delay, this module applies a time offset to make the data appear as real-time streams—perfect for development, testing, and demonstration purposes.

## Key Features

- ✅ **Standalone Module**: All resources (auth, datasets, functions, extraction pipelines) bundled together
- ✅ **Smart Sync Strategy**: Recent data sync for all time series + progressive historical backfill
- ✅ **Compact Logging**: Optimized for UI popups with progress tracking
- ✅ **Robust Error Handling**: Graceful handling of API errors and failures
- ✅ **Highly Configurable**: YAML-driven configuration for sync intervals, time offsets, and more
- ✅ **Zero Duplicate Data**: Intelligent tracking prevents re-syncing the same data

## Module Structure

```
open_industrial_data_sync/
├── auth/
│   └── oid_sync.Group.yaml              # Access control group definition
├── data_sets/
│   └── ds_oid_sync.DataSet.yaml         # Dataset for organizing resources
├── extraction_pipelines/
│   ├── ep_oid_sync.ExtractionPipeline.yaml  # Pipeline definition
│   └── ep_oid_sync.config.yaml          # Pipeline configuration
├── functions/
│   ├── fn_oid_sync.Function.yaml        # Function definition
│   ├── schedules.Schedule.yaml          # Function schedule (10-min intervals)
│   └── fn_oid_sync/
│       ├── handler.py                   # Main entry point
│       ├── dependencies.py              # Dependency injection
│       ├── requirements.txt             # Python dependencies
│       ├── services/
│       │   ├── ConfigService.py         # Configuration loading
│       │   ├── DataSyncService.py       # Data synchronization logic
│       │   └── LoggerService.py         # Compact logging
│       └── utils/
│           └── DataStructures.py        # Data classes
├── default.config.yaml                  # Module configuration variables
├── module.toml                          # Module metadata
├── README.md                            # This file
└── test_oid_sync.py                     # Validation test script
```

## Getting Started

Deploying this module into a Cognite Data Fusion (CDF) project is straightforward. All necessary resources (datasets, functions, extraction pipelines, auth groups) are bundled into a single module.

### Prerequisites

- **Python 3.11+**
- **Active CDF project** with CDF Toolkit configured
- **Open Industrial Data credentials**: You must generate a client secret to access OID
  - Visit: https://hub.cognite.com/open-industrial-data-211 (requires Cognite Hub account)
  - Scroll to "Generate client secret for OID" section
  - Select application type: **"Postman and Python SDK"** or **"Other Javascript SPA"**
  - Click **"Create Client Secret"** and copy the generated secret
  - Note: Secrets expire every 180 days
- **Time series must exist** in your target CDF project before syncing data
  - The module assumes PI time series with `external_id` prefix `pi:` already exist
  - If they don't exist, you'll need to create them first

### Deployment Steps

#### 1. Get Your Open Industrial Data Client Secret

**CRITICAL:** You must have OID credentials before deployment.

1. Login to https://hub.cognite.com/open-industrial-data-211
2. Generate client secret (valid for 180 days)
3. Add to your `.env` file:
   ```bash
   OPEN_ID_CLIENT_SECRET=your-generated-secret-here
   ```

#### 2. Configure the Module

Edit `modules/open_industrial_data_sync/default.config.yaml`:

```yaml
# REQUIRED: Update these values
oidDatasetExternalId: ds_oid_sync
instanceSpace: your_instance_space  # e.g., springfield_instances
groupSourceId: your-azure-ad-group-source-id

# Function authentication (use environment variables)
functionClientId: ${IDP_CLIENT_ID}
functionClientSecret: ${IDP_CLIENT_SECRET}

# Schedule (default: every 10 minutes)
scheduleCronExpression: "*/10 * * * *"
```

#### 3. Add Module to Your Project Configuration

Edit your `config.{env}.yaml` (e.g., `config.dev.yaml`):

```yaml
environment:
  name: dev
  project: your-project-name
  validation-type: dev
  selected:
    - modules/open_industrial_data_sync  # Add this line

variables:
  modules:
    open_industrial_data_sync:
      oidDatasetExternalId: ds_oid_sync
      instanceSpace: springfield_instances
      groupSourceId: your-azure-ad-group-source-id
      functionClientId: ${IDP_CLIENT_ID}
      functionClientSecret: ${IDP_CLIENT_SECRET}
```

#### 4. Build and Deploy

```bash
# Build the module
cdf build --env dev --verbose

# Dry run to preview changes
cdf deploy --env dev --dry-run --verbose

# Deploy to CDF
cdf deploy --env dev --verbose
```

#### 5. Verify Deployment

After deployment:
1. Check the CDF UI for the function: `fn_oid_sync`
2. Verify the extraction pipeline: `ep_oid_sync`
3. Confirm the function schedule is active
4. Monitor the first execution in the function logs

## Logging Output

The module uses compact logging optimized for small windows:

```
==================================================
Starting Open Industrial Data Sync
==================================================
[10:30:15] INFO: Fetching PI time series list from OID...
[10:30:17] INFO: ✓ Found 363 PI time series
[10:30:17] INFO: Syncing 363 TS from 169h-ago (recent 1h)
[10:30:20] INFO: Retrieved 12,450 datapoints, inserting...
[10:30:22] INFO: ✓ Inserted 12,450 datapoints
[10:30:22] INFO: Random backfill: pi:160731
[10:30:22] INFO: Syncing 1 TS from 12w-ago (backfill 12w)
[10:30:25] INFO: Retrieved 8,064 datapoints, inserting...
[10:30:26] INFO: ✓ Inserted 8,064 datapoints
==================================================
[10:30:26] INFO: Summary: 11.5s | TS: 364 | DPs: 20,514 | Errors: 0
==================================================
```

## Configuration

The module's behavior is controlled by the extraction pipeline configuration file (`ep_oid_sync.config.yaml`). See the detailed documentation embedded in `ep_oid_sync.ExtractionPipeline.yaml` for a comprehensive configuration guide.

### Key Configuration Parameters

**OID Connection** (connects to publicdata):
- `oid_connection.tenant_id`: Azure AD tenant for OID (default provided)
- `oid_connection.client_id`: Application ID for OID (default provided)
- `oid_connection.cluster`: CDF cluster (default: `api`)
- `oid_connection.project`: Project name (default: `publicdata`)

**Sync Configuration**:
- `sync_configuration.sync_realtime_start`: Recent data window (default: `15m-ago`)
- `sync_configuration.sync_all_end`: End boundary for syncs (default: `168h-ago`)
- `sync_configuration.sync_random_start`: Historical backfill range (default: `12w-ago`)
- `sync_configuration.instance_space`: Target space for time series data
- `sync_configuration.reset_backfill`: Set to `true` to restart backfill process

**Time Offset** (to simulate real-time):
- `time_offset.offset_weeks`: Shift data forward in weeks (default: `1`)
- `time_offset.offset_minutes`: Fine-tune offset in minutes (default: `10`)

**Logging**:
- `logging.log_level`: Log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`)

## How It Works

### Smart Backfill Strategy

**Every 10 minutes:**
1. All ~363 PI time series get the latest 15 minutes of data (simulating real-time updates)
2. One random un-backfilled time series gets historical data (12 weeks in 1-week batches)
3. When complete, the time series is tagged with `oid_backfilled: true` metadata
4. After ~60 hours, all series have full history and only real-time updates continue

**Benefits:**
- Zero duplicate data
- Memory-safe batching (processes 1 week at a time)
- Progressive backfill without external state tracking
- No gaps in real-time data

### Data Flow

```
┌─────────────────────────────────────┐
│ Open Industrial Data (publicdata)   │
│ - 363 PI time series                │
│ - Data delayed ~1 week              │
└─────────────┬───────────────────────┘
              │
              │ Fetch: Last 15min + Random backfill
              ▼
┌─────────────────────────────────────┐
│ fn_oid_sync Function                │
│ - Apply time offset (+1w +10min)   │
│ - Format for Data Model             │
│ - Track backfill progress           │
└─────────────┬───────────────────────┘
              │
              │ Insert time series data
              ▼
┌─────────────────────────────────────┐
│ Target CDF Project                  │
│ (Instance Space: e.g., springfield) │
│ - Real-time simulated data          │
│ - Progressive historical backfill   │
└─────────────────────────────────────┘
```

## Error Handling

The module handles:
- ✅ API connection failures
- ✅ Authentication errors
- ✅ Missing datapoints
- ✅ Rate limiting
- ✅ Timeout issues

All errors are logged with clear messages and the function returns a status dictionary.

## Return Value

```json
{
  "success": true,
  "time_series_synced": 364,
  "datapoints_inserted": 20514,
  "errors": 0
}
```

## Local Development and Testing

### Local Testing

You can test the function locally before deployment:

```bash
cd modules/open_industrial_data_sync
python test_oid_sync.py
```

This validation script mirrors the original notebook logic to ensure consistency.

### Local Function Execution

Run the function locally using CDF Toolkit:

```bash
cdf run function local fn_oid_sync
```

This allows you to validate function output and behavior before deploying to CDF.

### Debugging

Set the log level to `DEBUG` in `ep_oid_sync.config.yaml` for detailed execution traces:

```yaml
logging:
  log_level: "DEBUG"
```

## Troubleshooting

### Common Issues

**No data syncing:**
- Check that `sync_all_end` isn't too recent (OID has ~7 day delay)
- Verify time series exist in target project before syncing data
- Confirm the function schedule is active

**Authentication errors:**
- Regenerate client secret at https://hub.cognite.com/open-industrial-data-211
- Verify `OPEN_ID_CLIENT_SECRET` is set in your `.env` file
- Redeploy the module to update CDF function secrets

**Memory errors:**
- Function uses weekly batching to prevent OOM
- Reduce `sync_random_start` range if issues persist

**Missing time series:**
- Ensure time series with prefix `pi:` exist in target project
- Create them manually or use a transformation/ingestion workflow first

**Deployment errors:**
- Verify `groupSourceId` is correctly set in `default.config.yaml`
- Check that `instanceSpace` exists in your CDF project
- Ensure `IDP_CLIENT_ID` and `IDP_CLIENT_SECRET` env vars are set

## Migration Note

This module can replace `modules/sourcesystem/cdf_pi/functions/fn_open_id_feeder` with:
- ✅ Better structure following CDF Toolkit module patterns
- ✅ Standalone deployment (all resources bundled)
- ✅ Compact logging optimized for UI popups
- ✅ Improved error handling and retry logic
- ✅ YAML-driven configuration
- ✅ Comprehensive testing and validation

## Validation

The module has been validated against the original `ReadFromOpenIndustrialData.ipynb` notebook to ensure consistency and correctness.


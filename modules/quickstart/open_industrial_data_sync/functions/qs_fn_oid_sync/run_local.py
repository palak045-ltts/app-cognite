"""
Run the OID sync handler locally (same entry as CDF function).
Loads .env from repo root: emb-qsi-quickstart/.env

Required env: CDF_PROJECT, CDF_CLUSTER, IDP_TENANT_ID, IDP_CLIENT_ID, IDP_CLIENT_SECRET,
OPEN_ID_CLIENT_SECRET
Optional: EXTRACTION_PIPELINE_EXTERNAL_ID (defaults to qs_ep_oid_sync)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# qs_fn_oid_sync -> functions -> open_industrial_data_sync -> quickstart -> modules -> repo
_REPO_ROOT = Path(__file__).resolve().parents[5]

# Ensure imports resolve
_FN_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_FN_DIR))
os.chdir(_FN_DIR)

try:
    from dotenv import load_dotenv

    load_dotenv(_REPO_ROOT / ".env")
except ImportError:
    pass

from dependencies import create_client, get_env_variables
from handler import handle


def main() -> int:
    ec = get_env_variables()
    if not ec.open_id_client_secret:
        print("ERROR: Set OPEN_ID_CLIENT_SECRET in .env (OID Hub client secret).")
        return 1
    client = create_client(ec)
    result = handle(client, {"oid-secret": ec.open_id_client_secret})
    print(result)
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())

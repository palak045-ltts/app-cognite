#!/usr/bin/env python3
"""Add a stable leftmost 'key' column to RAW table CSV files for upsert on deploy."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WORKORDER_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/workorder.Table.csv"
WORKITEM_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/workitem.Table.csv"
WORKTASK_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/worktask.Table.csv"
WORKPACKAGE_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/workpackage.Table.csv"
DUMP_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_assets/raw/dump.Table.csv"
SHAREPOINT_FILES_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sharepoint/raw/files.Table.csv"
TIMESERIES_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_pi/raw/timeseries.Table.csv"


def strip_key_column(rows: list[list[str]]) -> list[list[str]]:
    if not rows or rows[0][0] != "key":
        return rows
    return [[col for i, col in enumerate(rows[0]) if i != 0]] + [
        [v for i, v in enumerate(row) if i != 0] for row in rows[1:]
    ]


def drop_duplicate_source(rows: list[list[str]]) -> list[list[str]]:
    header = rows[0]
    dup_idx = [i for i, name in enumerate(header) if name == "source"]
    if len(dup_idx) <= 1:
        return rows
    drop_idx = dup_idx[1]
    new_header = [col for i, col in enumerate(header) if i != drop_idx]
    new_rows = [new_header]
    for row in rows[1:]:
        new_rows.append([v for i, v in enumerate(row) if i != drop_idx])
    return new_rows


def write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows)


def idx_map(header: list[str]) -> dict[str, int]:
    return {name: i for i, name in enumerate(header)}


def add_key_column(rows: list[list[str]], keys: list[str]) -> list[list[str]]:
    header = rows[0]
    out = [["key", *header]]
    for row, key in zip(rows[1:], keys, strict=True):
        out.append([key, *row])
    return out


def validate_unique(keys: list[str], label: str) -> None:
    counts = Counter(keys)
    dup_groups = sum(1 for count in counts.values() if count > 1)
    if dup_groups:
        sample = next(key for key, count in counts.items() if count > 1)
        raise ValueError(f"{label}: duplicate keys ({dup_groups} groups), e.g. {sample!r}")
    print(f"{label}: {len(keys)} unique keys")


def process_workorder(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    rows = drop_duplicate_source(rows)
    header = rows[0]
    idx = idx_map(header)
    keys = [row[idx["sourceId"]] for row in rows[1:]]
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def process_workitem(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    rows = drop_duplicate_source(rows)
    header = rows[0]
    idx = idx_map(header)
    counters: dict[str, int] = defaultdict(int)
    keys: list[str] = []
    for row in rows[1:]:
        base = "|".join(
            row[idx[name]]
            for name in ("sourceId", "WORKORDER_NUMBER", "WORKORDER_ITEMNAME", "WORKORDER_TASKNUMBER")
        )
        counters[base] += 1
        keys.append(f"{base}|{counters[base]:03d}")
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def process_worktask(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    rows = drop_duplicate_source(rows)
    header = rows[0]
    idx = idx_map(header)
    if "KEY" not in idx:
        raise KeyError("worktask CSV is missing KEY column")
    keys = [row[idx["KEY"]] for row in rows[1:]]
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def process_workpackage(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    rows = drop_duplicate_source(rows)
    header = rows[0]
    idx = idx_map(header)
    counters: dict[str, int] = defaultdict(int)
    keys: list[str] = []
    for row in rows[1:]:
        base = "|".join(
            row[idx[name]] for name in ("sourceId", "WORKPACKAGE_NUMBER", "MODPROJECT_NUMBER")
        )
        counters[base] += 1
        keys.append(f"{base}|{counters[base]:03d}")
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def dump_row_key(row: list[str], idx: dict[str, int], row_number: int) -> str:
    tag_name = row[idx["WMT_TAG_NAME"]]
    if tag_name:
        return tag_name
    tag_id = row[idx["WMT_TAG_ID"]]
    if tag_id:
        return tag_id
    source_table = row[idx["SOURCE_TABLE"]]
    if source_table == "wmate_dba.wmt_system":
        return f"system:{row[idx['WMT_SYSTEM_CODE']]}"
    if source_table == "wmate_dba.wmt_location":
        return f"location:{row[idx['WMT_LOCATION_CODE']]}"
    global_id = row[idx["WMT_TAG_GLOBALID"]]
    if global_id:
        return f"global:{global_id}"
    return f"row:{row_number:05d}"


def process_dump(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    header = rows[0]
    idx = idx_map(header)
    keys = [dump_row_key(row, idx, row_number) for row_number, row in enumerate(rows[1:], start=1)]
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def process_sharepoint_files(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    header = rows[0]
    idx = idx_map(header)
    keys = [row[idx["name"]] for row in rows[1:]]
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def process_timeseries(path: Path) -> None:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = strip_key_column(list(csv.reader(fh)))
    header = rows[0]
    idx = idx_map(header)
    keys = [row[idx["externalId"]] for row in rows[1:]]
    validate_unique(keys, path.name)
    write_csv(path, add_key_column(rows, keys))


def main() -> None:
    process_workorder(WORKORDER_CSV)
    process_workitem(WORKITEM_CSV)
    process_worktask(WORKTASK_CSV)
    process_workpackage(WORKPACKAGE_CSV)
    process_dump(DUMP_CSV)
    process_sharepoint_files(SHAREPOINT_FILES_CSV)
    process_timeseries(TIMESERIES_CSV)
    print("Done.")


if __name__ == "__main__":
    main()

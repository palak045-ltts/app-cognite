import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(path: Path, key_fn, label: str) -> None:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    keys = [key_fn(r) for r in rows]
    counts = Counter(keys)
    dup_groups = sum(1 for value in counts.values() if value > 1)
    print(f"{label}: rows={len(rows)} unique={len(counts)} dup_groups={dup_groups}")
    if dup_groups:
        for key, count in counts.most_common(3):
            if count > 1:
                print(f"  sample dup {key!r} x{count}")


base = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw"
check(base / "workitem.Table.csv", lambda r: r["sourceId"], "workitem sourceId")
check(
    base / "workitem.Table.csv",
    lambda r: "|".join(
        [r["sourceId"], r["WORKORDER_NUMBER"], r["WORKORDER_ITEMNAME"], r["WORKORDER_TASKNUMBER"]]
    ),
    "workitem composite",
)
check(base / "workpackage.Table.csv", lambda r: r["sourceId"], "workpackage sourceId")
check(base / "workpackage.Table.csv", lambda r: r["WORKPACKAGE_NUMBER"], "workpackage number")
check(base / "worktask.Table.csv", lambda r: r.get("KEY", ""), "worktask KEY")
check(base / "worktask.Table.csv", lambda r: r["sourceId"], "worktask sourceId")

"""Cross-check the distributed, compact edition without HTTP or a provider account."""

import gzip
import hashlib
import json
from pathlib import Path


def test_monitor_release() -> None:
    root = Path("apps/web/public/monitor")
    package = Path("packages/market-almanac/src/market_almanac")
    index = json.loads((root / "index.json").read_text())
    files = json.loads((package / "globaldata/market_release.json").read_text())
    prices = json.loads((package / "globaldata/prices_release.json").read_text())
    context = json.loads((package / "context/context_release.json").read_text())
    binary = (root / (index["sha"] + ".bin")).read_bytes()
    assert hashlib.sha256(binary).hexdigest() == index["sha"]
    data = json.loads(gzip.decompress(binary))
    assert data["schema"] == index["schema"] == 1
    assert data["release"] == index["release"]
    assert data["checks"]["catalog_sha256"] == files["global_series_catalog.parquet"]
    assert data["checks"]["shock_sha256"] == files["shock_catalog.parquet"]
    assert {k: v["snapshot"] for k, v in data["countries"].items()} == prices["snapshots"]
    assert data["context"] == index["context"] == context["snapshot_id"]
    rows = data["rows"]
    assert len(rows) == len({r[0] for r in rows}) == index["series"]
    assert max(r[8] for r in rows) == index["latest"]
    for r in rows:
        assert r[1] in data["countries"] and r[2] in data["foods"] and r[9] > 0
        assert r[16] >= r[17] + r[18]
        if r[14]:
            assert r[10] is not None and r[14] * r[10] > 0
    for hit in index["examples"]:
        match = next(r for r in rows if r[0] == hit["series"])
        assert match[8] == hit["period"] and match[10] == hit["mom"]

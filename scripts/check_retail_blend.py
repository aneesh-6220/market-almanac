"""Replay the example's merged forecasts and country-balanced scores using only Python stdlib."""

import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from io import TextIOWrapper
from statistics import fmean
from zipfile import ZipFile


def verify(path):
    with ZipFile(path) as files:
        manifest = json.loads(files.read("manifest.json"))
        for key, expected in manifest["files"].items():
            if hashlib.sha256(files.read(key)).hexdigest() != expected:
                raise ValueError(f"hash mismatch: {key}")
        with files.open("predictions.csv") as table:
            rows = list(csv.DictReader(TextIOWrapper(table, encoding="utf-8")))
        scores = json.loads(files.read("scores.json"))
    matched = [row for row in rows if row["status"] == "scored"]
    if len(matched) != scores["reference"] or len(rows) != scores["scheduled"] or len(matched) != scores["common"]:
        raise ValueError("incomplete coverage")
    errors: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in matched:
        expected = math.sqrt(float(row["no_change"]) * float(row["seasonal"]))
        if not math.isclose(expected, float(row["challenger"]), rel_tol=1e-10):
            raise ValueError("incorrect blend")
        error = abs(math.log(expected / float(row["actual"])))
        errors[row["country"]][row["commodity"]][row["series_id"]].append(error)
    score = fmean(fmean(fmean(fmean(v) for v in group.values()) for group in c.values()) for c in errors.values())
    if not math.isclose(score, scores["full_reference"]["challenger"]["mae"], rel_tol=1e-10):
        raise ValueError("incorrect weighted error")
    return score


if __name__ == "__main__":
    print(verify(sys.argv[1]))

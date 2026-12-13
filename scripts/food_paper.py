"""Build the version-specific draft and figure from the public results, without external services."""

import json
from pathlib import Path

DOC = Path("docs/benchmark")
OUT = Path("apps/web/public/benchmark")


def table(headers, rows):
    return "\n".join("| " + " | ".join(row) + " |" for row in (headers, ["---"] * len(headers), *rows))


def draw(methods):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 440" role="img">',
        "<title>Weighted mean absolute log errors, lower is better</title>",
        '<rect width="660" height="440" fill="#faf8f2"/>',
        '<g font-family="sans-serif" font-size="15" fill="#183b36">',
        '<text x="24" y="32" font-weight="bold">Weighted mean absolute log error · common sample</text>',
    ]
    for i, m in enumerate(methods):
        y = 58 + 34 * i
        color = "#ae532b" if m["name"] == "economic" else "#26756a"
        svg.extend(
            [
                f'<text x="24" y="{y + 14}">{m["name"].replace("_", " ").capitalize()}</text>',
                f'<rect x="160" y="{y}" width="{m["mae"] * 2800:.2f}" height="17" fill="{color}"/>',
                f'<text x="565" y="{y + 14}">{m["mae"]:.5f}</text>',
            ]
        )
    (DOC / "loss.svg").write_text("\n".join([*svg, "</g></svg>", ""]))


def main():
    s = json.loads((OUT / "summary.json").read_text())
    simulations = json.loads((OUT / "simulation.json").read_text())
    draw(s["methods"])
    data = {
        k: f"{s[k]:,}"
        for k in (
            "eligible",
            "observations",
            "series",
            "eligible_countries",
            "scored",
            "scored_series",
            "scored_countries",
            "failed",
            "withheld",
            "missing",
            "scheduled",
        )
    }
    data.update({r["baseline"]: f"{r['delta']:+.6f}" for r in s["contrasts"]})
    data["brier"] = f"{s['brier']:.5f}"
    data["methods"] = table(
        ["Model", "MAE", "RMSE", "Bias", "Skill"],
        [[r["name"], *[f"{r[k]:.6f}" for k in ("mae", "rmse", "bias")], f"{r['skill']:.2%}"] for r in s["methods"]],
    )
    data["contrasts"] = table(
        ["Comparator", "Difference", "Lower 2.5%", "Upper 97.5%"],
        [[r["baseline"], *[f"{r[k]:+.6f}" for k in ("delta", "low", "high")]] for r in s["contrasts"]],
    )
    data["simulation"] = table(
        ["Persistence", "Shift (SD)", "Rejection frequency"],
        [[str(r["rho"]), str(r["shift_sd"]), f"{r['rejection_rate']:.1%}"] for r in simulations],
    )
    r = s["robustness"]
    checks = [[k, f"{r[k]:+.7f}"] for k in ("equal_rows", "capped")]
    for k in ("omit_country", "omit_month"):
        v = r[k].values()
        checks.append([k, f"{min(v):+.7f} to {max(v):+.7f}"])
    for k in ("later_cpi", "matched_training"):
        checks.append([k, f"{r[k]['delta']:+.7f}"])
    for k in ("penalties", "regimes"):
        checks.extend([[f"{k} {name}", f"{v['delta']:+.7f}"] for name, v in r[k].items()])
    data["robustness"] = table(["Check", "CPI minus history MAE"], checks)
    top = r["largest"]
    data["robustness"] += (
        f"\n\nLargest absolute weighted contribution came from {top['series_id']} in {top['target']} "
        f"({top['contribution']:+.7f}). The large-change group has absolute prior three-month log growth "
        "of at least 0.10. The capped comparison limits each absolute error to 0.20. "
        "The three- and twelve-month block ranges in summary.json also cross zero for both contrasts."
    )
    text = (DOC / "paper.md.in").read_text()
    for k, v in data.items():
        text = text.replace(f"@{k}@", v)
    if "@" in text:
        raise ValueError("unresolved template")
    (DOC / "paper.md").write_text(text)


if __name__ == "__main__":
    main()

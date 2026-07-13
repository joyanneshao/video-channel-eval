"""price_catalog.py — 维护 price_catalog.yaml,跨渠道 per-video 价格目录。

子命令:
  add <reports_dir>      从评测产物自动抽取价格写入 catalog
  dump [--resolution R]  渲染 pivot 表(模型 × 分辨率)
  compare <a> <b>        跨渠道对比表
  validate               检查 last_updated 是否 > 30 天

口径锁定:
  per_video_usd = 5 秒视频 1 个 video 的美元单价;
  generate_audio = false;
  ratio 同档下不影响价格。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "price_catalog.yaml"
DEFAULT_USD_TO_CNY = Decimal("7.2")
STALE_DAYS = 30


def _load() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"catalog not found at {CATALOG_PATH}")
    return _yaml_load(CATALOG_PATH)


def _save(data: dict[str, Any]) -> None:
    import yaml
    data["last_updated"] = date.today().isoformat()
    CATALOG_PATH.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False)
    )


def _today() -> str:
    return date.today().isoformat()


def _yaml_load(path: Path) -> dict[str, Any]:
    try:
        import yaml
        return yaml.safe_load(path.read_text())
    except ImportError:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from yaml_compat import safe_load
        return safe_load(path.read_text())


# ---------------------------------------------------------------------- add

def cmd_add(reports_dir: Path) -> int:
    """Extract price entries from reports/<dir> and merge into catalog."""
    reports_dir = reports_dir.resolve()
    channel_yaml = reports_dir / "channel.yaml"
    results_dir = reports_dir / "results"
    if not channel_yaml.exists():
        print(f"ERROR: missing {channel_yaml}", file=sys.stderr)
        return 2
    if not results_dir.exists():
        print(f"ERROR: missing {results_dir}", file=sys.stderr)
        return 2

    channel_cfg = _yaml_load(channel_yaml)
    channel_id = channel_cfg.get("channel_id") or reports_dir.name.split("_")[0]
    extra = channel_cfg.get("extra_params") or {}
    resolution = extra.get("resolution") or "480p"

    new_entries: list[dict[str, Any]] = []
    for path in sorted(results_dir.glob("*.json")):
        if path.name == "summary.json":
            continue
        data = json.loads(path.read_text())
        if data.get("status") != "OK":
            # Failed cells: record null price as "not supported / RETRY" evidence
            entry = _make_failed_entry(channel_id, data, resolution, reports_dir)
            if entry:
                new_entries.append(entry)
            continue

        entry = _make_success_entry(channel_id, data, resolution, reports_dir)
        if entry:
            new_entries.append(entry)

    if not new_entries:
        print(f"no entries extracted from {reports_dir}")
        return 1

    catalog = _load()
    existing = catalog.setdefault("entries", [])
    added, skipped = 0, 0
    for entry in new_entries:
        if _is_duplicate(existing, entry):
            skipped += 1
            continue
        existing.append(entry)
        added += 1

    _save(catalog)
    print(f"added {added} entries, skipped {skipped} duplicates → {CATALOG_PATH}")
    return 0


def _make_success_entry(channel_id: str, data: dict, resolution: str, reports_dir: Path) -> Optional[dict]:
    model = data.get("model")
    mode = data.get("mode")
    if not model or not mode:
        return None

    per_video_usd, native = _extract_price(channel_id, data)
    if per_video_usd is None:
        return None

    entry = {
        "channel": channel_id,
        "model": model,
        "input_type": mode,
        "resolution": resolution,
        "per_video_usd": float(per_video_usd),
        "source": _classify_source(channel_id, data),
        "sample_size": 1,
        "measured_at": _today(),
        "_origin": str(reports_dir.relative_to(REPO_ROOT)),
    }
    if native:
        entry["per_video_native"] = native
    if data.get("tx_ref"):
        entry["tx_ref"] = data["tx_ref"]
    return entry


def _make_failed_entry(channel_id: str, data: dict, resolution: str, reports_dir: Path) -> Optional[dict]:
    model = data.get("model")
    mode = data.get("mode")
    if not model or not mode:
        return None
    return {
        "channel": channel_id,
        "model": model,
        "input_type": mode,
        "resolution": resolution,
        "per_video_usd": None,
        "source": _classify_source(channel_id, data),
        "sample_size": 1,
        "measured_at": _today(),
        "notes": f"failed: status={data.get('status')}, capability={data.get('capability')}",
        "_origin": str(reports_dir.relative_to(REPO_ROOT)),
    }


def _extract_price(channel_id: str, data: dict) -> tuple[Optional[Decimal], Optional[dict]]:
    """Return (per_video_usd, optional native unit dict)."""
    # api_key channels with explicit backend_charge field (kuaizi style)
    bc = data.get("backend_charge")
    if isinstance(bc, dict):
        usd = bc.get("usd_at_7.2") or bc.get("usd")
        if usd is not None:
            native = None
            if "cny" in bc or "points" in bc:
                native = {
                    "value": float(bc.get("points") or bc.get("cny") or 0),
                    "unit": bc.get("unit") or "points",
                    "cny": float(bc.get("cny", 0)),
                }
            return Decimal(str(usd)), native

    # wallet channels: cost_delta is USDC (≈ USD)
    cost_delta = data.get("cost_delta")
    if cost_delta is not None and cost_delta != "0":
        try:
            v = Decimal(str(cost_delta)).copy_abs()
            return v, None
        except Exception:
            pass
    return None, None


def _classify_source(channel_id: str, data: dict) -> str:
    if data.get("backend_charge"):
        return "measured_backend"
    if data.get("tx_ref"):
        return "measured_wallet"
    return "measured_unknown"


def _is_duplicate(existing: list[dict], entry: dict) -> bool:
    keys = ("channel", "model", "input_type", "resolution")
    for e in existing:
        if all(e.get(k) == entry.get(k) for k in keys):
            # Same cell already there. Skip unless price differs significantly.
            old = e.get("per_video_usd")
            new = entry.get("per_video_usd")
            if old is None and new is None:
                return True
            if old and new and abs(float(old) - float(new)) < 0.001:
                return True
    return False


# --------------------------------------------------------------------- dump

def cmd_dump(resolution_filter: Optional[str] = None) -> int:
    catalog = _load()
    entries = catalog.get("entries") or []
    if resolution_filter:
        entries = [e for e in entries if e.get("resolution") == resolution_filter]

    # Group: (channel, model) → {resolution → usd}
    by_row: dict[tuple[str, str], dict[str, Any]] = {}
    resolutions: set[str] = set()
    for e in entries:
        row_key = (e["channel"], e["model"])
        res = e["resolution"]
        resolutions.add(res)
        cell = by_row.setdefault(row_key, {})
        # Prefer measured > doc; if duplicate, keep the cheaper measurement
        existing = cell.get(res)
        new_val = e.get("per_video_usd")
        if existing is None:
            cell[res] = {"usd": new_val, "input_type": e.get("input_type"), "source": e.get("source")}
        elif new_val is not None and existing.get("usd") is not None:
            # Multiple samples: keep the lower price + bump sample
            if new_val < existing["usd"]:
                existing["usd"] = new_val
                existing["source"] = e.get("source")

    res_order = ["480p", "720p", "1080p"]
    res_cols = [r for r in res_order if r in resolutions] + sorted(
        r for r in resolutions if r not in res_order
    )

    print(f"# Per-video 价格 pivot (USD, 5s · audio=false)")
    print(f"# last_updated: {catalog.get('last_updated', 'n/a')}")
    print(f"# 1 USD = ¥{catalog.get('exchange_rate', {}).get('usd_to_cny', DEFAULT_USD_TO_CNY)}")
    print()

    headers = ["channel · model"] + res_cols + ["source"]
    rows: list[list[str]] = []
    for (ch, model), cells in sorted(by_row.items()):
        row = [f"{ch} · {model}"]
        sample_source = ""
        for r in res_cols:
            cell = cells.get(r)
            if cell is None:
                row.append("—")
            elif cell["usd"] is None:
                row.append("❌ unsupported")
            else:
                input_type = cell.get("input_type", "")
                row.append(f"${cell['usd']:.4f} ({input_type})")
                sample_source = cell.get("source", "")
        row.append(sample_source)
        rows.append(row)

    _print_table(headers, rows)
    return 0


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*["-" * w for w in widths]))
    for row in rows:
        print(fmt.format(*[str(c) for c in row]))


# ------------------------------------------------------------------ compare

def cmd_compare(channel_a: str, channel_b: str) -> int:
    catalog = _load()
    entries = catalog.get("entries") or []
    a = [e for e in entries if e["channel"] == channel_a]
    b = [e for e in entries if e["channel"] == channel_b]
    if not a:
        print(f"no entries for channel {channel_a!r}", file=sys.stderr)
        return 2
    if not b:
        print(f"no entries for channel {channel_b!r}", file=sys.stderr)
        return 2

    # Pivot by (input_type, resolution)
    def pivot(es: list[dict]) -> dict:
        out: dict[tuple[str, str], list[float]] = {}
        for e in es:
            if e.get("per_video_usd") is None:
                continue
            k = (e["input_type"], e["resolution"])
            out.setdefault(k, []).append(float(e["per_video_usd"]))
        return {k: min(v) for k, v in out.items()}  # take cheapest measured

    pa = pivot(a)
    pb = pivot(b)
    keys = sorted(set(pa) | set(pb))

    print(f"# {channel_a} vs {channel_b} (per-video USD, 5s, audio=false)")
    print()
    headers = ["input_type · resolution", channel_a, channel_b, "ratio (b/a)"]
    rows: list[list[str]] = []
    for k in keys:
        a_val = pa.get(k)
        b_val = pb.get(k)
        a_str = f"${a_val:.4f}" if a_val is not None else "—"
        b_str = f"${b_val:.4f}" if b_val is not None else "—"
        if a_val and b_val:
            ratio = b_val / a_val
            ratio_str = f"{ratio:.2f}× ({'+' if ratio > 1 else ''}{(ratio - 1) * 100:.0f}%)"
        else:
            ratio_str = "—"
        rows.append([f"{k[0]} · {k[1]}", a_str, b_str, ratio_str])

    _print_table(headers, rows)
    return 0


# ----------------------------------------------------------------- validate

def cmd_validate() -> int:
    catalog = _load()
    last = catalog.get("last_updated")
    if not last:
        print("⚠️  last_updated 字段缺失")
        return 1
    try:
        last_dt = datetime.fromisoformat(last).date()
    except ValueError:
        print(f"⚠️  last_updated 格式异常: {last!r}")
        return 1
    age = (date.today() - last_dt).days
    print(f"last_updated: {last} ({age} days ago)")
    if age > STALE_DAYS:
        print(f"⚠️  catalog 已 {age} 天未更新(阈值 {STALE_DAYS} 天) — 重跑评测并 `add` 刷新")
        return 1

    # Sanity per-entry
    entries = catalog.get("entries") or []
    n_doc = sum(1 for e in entries if e.get("source") == "doc")
    n_measured = sum(1 for e in entries if "measured" in (e.get("source") or ""))
    n_failed = sum(1 for e in entries if e.get("per_video_usd") is None)
    print(f"entries: {len(entries)} (doc {n_doc}, measured {n_measured}, failed/null {n_failed})")
    return 0


# --------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="extract prices from reports/<dir> into catalog")
    p_add.add_argument("reports_dir", type=Path)

    p_dump = sub.add_parser("dump", help="render pivot table")
    p_dump.add_argument("--resolution", help="filter to one resolution (e.g. 480p)")

    p_cmp = sub.add_parser("compare", help="compare two channels")
    p_cmp.add_argument("channel_a")
    p_cmp.add_argument("channel_b")

    sub.add_parser("validate", help="check last_updated staleness")

    args = p.parse_args(argv)
    if args.cmd == "add":
        return cmd_add(args.reports_dir)
    if args.cmd == "dump":
        return cmd_dump(args.resolution)
    if args.cmd == "compare":
        return cmd_compare(args.channel_a, args.channel_b)
    if args.cmd == "validate":
        return cmd_validate()
    return 1


if __name__ == "__main__":
    sys.exit(main())

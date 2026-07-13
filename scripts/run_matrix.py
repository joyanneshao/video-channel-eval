"""run_matrix.py — drive the {models} × {i2v, t2v} evaluation matrix.

Reads channel.yaml + inputs.json from <reports_dir>, runs each cell
serially through the channel adapter, and writes results/<model>_<mode>.json
plus results/summary.json. Tolerant to crashes: each cell lands on disk
immediately, --resume skips cells whose file already exists.

Layout expected:
  <reports_dir>/
    channel.yaml
    inputs.json
    .env             (loaded for credentials, never committed)
    results/         (created if missing)

See SOP §2.2 for the algorithm and §3.2 for resume semantics.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from adapters.base import (  # noqa: E402
    CallResult,
    CapabilityHint,
    CostBaseline,
    adapter_from_channel_yaml,
)
from adapters.wallet_x402 import _load_env_file  # noqa: E402


def _safe_name(model: str) -> str:
    return model.replace("/", "-").replace(" ", "_")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _baseline_dict(b: CostBaseline | None) -> dict[str, Any] | None:
    return b.to_dict() if b else None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run the video channel evaluation matrix.")
    p.add_argument("reports_dir", type=Path, help="Per-evaluation directory containing channel.yaml + inputs.json")
    p.add_argument("--resume", action="store_true", help="Skip cells whose result file already exists")
    p.add_argument("--dry-run", action="store_true", help="Print the planned cells without calling the channel")
    p.add_argument("--model", help="Limit to a single model id")
    p.add_argument("--mode", choices=["i2v", "t2v"], help="Limit to a single mode")
    args = p.parse_args(argv)

    reports_dir: Path = args.reports_dir.resolve()
    channel_yaml = reports_dir / "channel.yaml"
    inputs_path = reports_dir / "inputs.json"
    results_dir = reports_dir / "results"
    summary_path = results_dir / "summary.json"

    if not channel_yaml.exists():
        print(f"ERROR: missing {channel_yaml}", file=sys.stderr)
        return 2
    if not inputs_path.exists():
        print(f"ERROR: missing {inputs_path}", file=sys.stderr)
        return 2
    results_dir.mkdir(parents=True, exist_ok=True)

    channel_cfg = _load_yaml(channel_yaml)
    inputs_bytes = inputs_path.read_bytes()
    inputs = json.loads(inputs_bytes)
    inputs_sha = _sha256(inputs_bytes)
    models = list(channel_cfg.get("models") or [])
    if args.model:
        if args.model not in models:
            print(f"ERROR: --model {args.model!r} not in channel.yaml models", file=sys.stderr)
            return 2
        models = [args.model]
    modes = [args.mode] if args.mode else ["i2v", "t2v"]

    cells = [(m, mode) for m in models for mode in modes]
    print(f"channel:        {channel_cfg.get('channel_id', '?')}")
    print(f"auth.mode:      {(channel_cfg.get('auth') or {}).get('mode', '?')}")
    print(f"reports_dir:    {reports_dir}")
    print(f"inputs_sha256:  {inputs_sha}")
    print(f"planned cells:  {len(cells)} ({', '.join(f'{m}·{mode}' for m, mode in cells)})")

    if args.dry_run:
        print("(dry-run) skipping adapter init and real calls. summary.json not written.")
        return 0

    _load_env_file(reports_dir / ".env")

    adapter = adapter_from_channel_yaml(channel_yaml)
    started_at = _now_iso()
    initial = adapter.get_cost_baseline()
    print(f"initial cost:   {initial.value} {initial.unit} (source={initial.source})")

    cell_records: list[dict[str, Any]] = []
    for model, mode in cells:
        result_path = results_dir / f"{_safe_name(model)}_{mode}.json"
        if args.resume and result_path.exists():
            print(f"  skip (resume): {result_path.name}")
            cell_records.append(json.loads(result_path.read_text()))
            continue

        print(f"  → {model} · {mode}")
        try:
            result: CallResult = adapter.call(model, mode, inputs)
        except Exception as e:
            # Defensive: adapters shouldn't raise, but record if they do.
            payload = {
                "model": model,
                "mode": mode,
                "status": "FAIL_ADAPTER_EXC",
                "elapsed_s": 0.0,
                "capability": CapabilityHint.UNKNOWN.value,
                "error": {"message": str(e), "type": type(e).__name__},
            }
            result_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
            cell_records.append(payload)
            print(f"    !! adapter raised: {type(e).__name__}: {e}")
            continue

        payload = result.to_dict()
        result_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        cell_records.append(payload)
        cost_delta = payload.get("cost_delta")
        print(f"    {payload['status']}  capability={payload['capability']}  Δ={cost_delta}  elapsed={payload['elapsed_s']}s")

    print("waiting 30s before final cost baseline (SOP §3.1.6)...")
    time.sleep(30)
    final = adapter.get_cost_baseline()
    finished_at = _now_iso()
    print(f"final cost:     {final.value} {final.unit}")

    _write_summary(
        summary_path,
        channel_cfg=channel_cfg,
        inputs_sha=inputs_sha,
        cells_planned=cells,
        cell_results=cell_records,
        initial=initial,
        final=final,
        started_at=started_at,
        finished_at=finished_at,
        dry_run=False,
    )
    total_spent = (initial.value - final.value) if (initial and final) else None
    print(f"total spent:    {total_spent}")
    return 0


def _write_summary(
    summary_path: Path,
    *,
    channel_cfg: dict[str, Any],
    inputs_sha: str,
    cells_planned: list[tuple[str, str]],
    cell_results: list[dict[str, Any]],
    initial: CostBaseline | None,
    final: CostBaseline | None,
    started_at: str,
    finished_at: str,
    dry_run: bool,
) -> None:
    capabilities: dict[str, dict[str, str]] = {}
    for rec in cell_results:
        capabilities.setdefault(rec["model"], {})[rec["mode"]] = rec.get("capability", "UNKNOWN")

    total_spent = None
    if initial and final:
        try:
            total_spent = str(Decimal(str(initial.value)) - Decimal(str(final.value)))
        except Exception:
            total_spent = None

    summary = {
        "channel_id": channel_cfg.get("channel_id"),
        "auth_mode": (channel_cfg.get("auth") or {}).get("mode"),
        "inputs_sha256": inputs_sha,
        "started_at": started_at,
        "finished_at": finished_at,
        "dry_run": dry_run,
        "cells_planned": [{"model": m, "mode": mode} for m, mode in cells_planned],
        "capabilities": capabilities,
        "initial_cost_baseline": _baseline_dict(initial),
        "final_cost_baseline": _baseline_dict(final),
        "total_spent": total_spent,
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"summary → {summary_path}")


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
        return yaml.safe_load(path.read_text())
    except ImportError:
        from yaml_compat import safe_load
        return safe_load(path.read_text())


if __name__ == "__main__":
    sys.exit(main())

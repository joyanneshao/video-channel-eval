"""verify.py — backfill ffprobe + Basescan facts into results/*.json.

Reads each results/<model>_<mode>.json that has a video_url and runs
`ffprobe -of json` against it; reads tx_ref and queries Basescan for
the USDC transfer + gas. Both writes go into a `verified` field, never
overwriting the original raw_response (see SOP §2.3).

api_key mode billing verification is per-channel and not implemented here.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

USDC_BASE_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
USDC_DECIMALS = 6
BASESCAN_API = "https://api.basescan.org/api"


def ffprobe_video(url: str) -> Optional[dict[str, Any]]:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration,r_frame_rate,codec_name",
        "-of", "json",
        url,
    ]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=60)
    except subprocess.CalledProcessError as e:
        return {"error": e.output.decode(errors="replace")}
    except subprocess.TimeoutExpired:
        return {"error": "ffprobe timeout"}
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return None
    streams = data.get("streams") or []
    if not streams:
        return None
    s = streams[0]
    return {
        "width": s.get("width"),
        "height": s.get("height"),
        "duration": float(s["duration"]) if s.get("duration") else None,
        "r_frame_rate": s.get("r_frame_rate"),
        "codec": s.get("codec_name"),
    }


def basescan_tx(tx_hash: str, api_key: Optional[str] = None) -> Optional[dict[str, Any]]:
    """Return USDC amount + gas in USD-ish denominations for a Base tx.

    Uses the public eth_getTransactionReceipt + token-tx-list endpoints.
    Returns None on transport failure; partial results are kept if at
    least one sub-query succeeded.
    """
    out: dict[str, Any] = {"tx_hash": tx_hash}

    receipt = _basescan_call({
        "module": "proxy", "action": "eth_getTransactionReceipt", "txhash": tx_hash,
    }, api_key)
    if receipt and isinstance(receipt.get("result"), dict):
        r = receipt["result"]
        gas_used = _hex_to_int(r.get("gasUsed"))
        effective_gas = _hex_to_int(r.get("effectiveGasPrice"))
        if gas_used is not None and effective_gas is not None:
            gas_wei = gas_used * effective_gas
            out["gas_eth"] = str(Decimal(gas_wei) / Decimal(10**18))
        out["tx_status"] = "success" if r.get("status") == "0x1" else "fail"

    tokens = _basescan_call({
        "module": "account", "action": "tokentx",
        "contractaddress": USDC_BASE_CONTRACT,
        "startblock": 0, "endblock": 99999999, "sort": "desc",
    }, api_key)
    if tokens and isinstance(tokens.get("result"), list):
        for entry in tokens["result"]:
            if entry.get("hash", "").lower() == tx_hash.lower():
                raw = entry.get("value")
                try:
                    out["usdc_amount"] = str(Decimal(raw) / (Decimal(10) ** USDC_DECIMALS))
                except Exception:
                    pass
                out["from"] = entry.get("from")
                out["to"] = entry.get("to")
                break

    if len(out) == 1:
        return None
    return out


def _basescan_call(params: dict[str, Any], api_key: Optional[str]) -> Optional[dict[str, Any]]:
    if api_key:
        params = {**params, "apikey": api_key}
    url = f"{BASESCAN_API}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def _hex_to_int(s: Any) -> Optional[int]:
    if not isinstance(s, str) or not s.startswith("0x"):
        return None
    try:
        return int(s, 16)
    except ValueError:
        return None


def verify_dir(reports_dir: Path, *, basescan_key: Optional[str] = None) -> int:
    results = sorted((reports_dir / "results").glob("*.json"))
    if not results:
        print(f"no results/*.json under {reports_dir}", file=sys.stderr)
        return 1

    auth_mode = None
    channel_yaml = reports_dir / "channel.yaml"
    if channel_yaml.exists():
        try:
            import yaml
            auth_mode = (yaml.safe_load(channel_yaml.read_text()).get("auth") or {}).get("mode")
        except Exception:
            pass

    changed = 0
    for path in results:
        if path.name == "summary.json":
            continue
        data = json.loads(path.read_text())
        verified = data.get("verified") or {}

        video_url = data.get("video_url")
        if video_url and "video" not in verified:
            print(f"  ffprobe {path.name}")
            v = ffprobe_video(video_url)
            if v is not None:
                verified["video"] = v

        if auth_mode == "wallet":
            tx_ref = data.get("tx_ref")
            if tx_ref and "tx" not in verified:
                print(f"  basescan {tx_ref[:14]}…")
                t = basescan_tx(tx_ref, basescan_key)
                if t is not None:
                    verified["tx"] = t
        elif auth_mode == "api_key":
            verified.setdefault(
                "billing_note",
                "api_key billing verification is per-channel; implement in your adapter.",
            )

        if verified and verified != data.get("verified"):
            data["verified"] = verified
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
            changed += 1

    print(f"verified updates written: {changed} file(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Backfill ffprobe + Basescan into results/*.json")
    p.add_argument("reports_dir", type=Path)
    args = p.parse_args(argv)

    if not shutil.which("ffprobe"):
        print("ERROR: ffprobe not on PATH. Install with: brew install ffmpeg", file=sys.stderr)
        return 2

    import os
    return verify_dir(args.reports_dir.resolve(), basescan_key=os.environ.get("BASESCAN_API_KEY"))


if __name__ == "__main__":
    sys.exit(main())

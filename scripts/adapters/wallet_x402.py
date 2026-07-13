"""x402 wallet adapter (USDC on Base, e.g. BlockRun.ai).

Pays via x402 protocol: client signs an EIP-712 payload locally, server
verifies + draws USDC. SOP §5.1 mandates that authoritative cost comes
from on-chain Basescan rather than the SDK's cached balance.

This module imports blockrun_llm lazily in __init__, so importing the
adapter module itself does not require the SDK to be installed.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any, Mapping, Optional

from .base import (
    AdapterError,
    CallResult,
    CapabilityHint,
    ChannelAdapter,
    CostBaseline,
    Mode,
)

# USDC on Base (mainnet). Source: https://basescan.org/token/0x833589...
USDC_BASE_CONTRACT = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
USDC_DECIMALS = 6
BASE_RPC_URL = "https://mainnet.base.org"
ERC20_BALANCE_OF_SELECTOR = "0x70a08231"


def _load_env_file(path: Path) -> None:
    """Mutate os.environ with KEY=VALUE lines from `path`, ignoring blanks
    and comments. Existing env vars take precedence (setdefault)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


class WalletX402Adapter(ChannelAdapter):
    def __init__(self, channel_cfg: dict[str, Any], env: Mapping[str, str]) -> None:
        super().__init__(channel_cfg, env)
        auth = channel_cfg.get("auth") or {}
        sdk = channel_cfg.get("sdk") or {}
        cost = channel_cfg.get("cost_tracking") or {}

        key_env = auth.get("key_env") or "BLOCKRUN_WALLET_KEY"
        if not env.get(key_env):
            raise AdapterError(
                f"{key_env} not set in environment (load via .env in reports/<…>/)",
                kind="auth",
            )

        pkg = sdk.get("package") or "blockrun_llm"
        client_cls = sdk.get("client_class") or "VideoClient"
        # Normalize "blockrun-llm" → "blockrun_llm" for Python imports.
        module_name = pkg.replace("-", "_")
        try:
            mod = import_module(module_name)
            types_mod = import_module(f"{module_name}.types")
        except ImportError as e:
            raise AdapterError(
                f"SDK package {pkg!r} not installed: pip install {pkg}",
                kind="server",
            ) from e

        client_klass = getattr(mod, client_cls)
        self.client = client_klass()
        self.api_error_cls = getattr(types_mod, "APIError", Exception)
        self.payment_error_cls = getattr(types_mod, "PaymentError", Exception)

        self._wallet_addr: Optional[str] = None
        if hasattr(self.client, "get_wallet_address"):
            try:
                self._wallet_addr = self.client.get_wallet_address()
            except Exception:
                self._wallet_addr = None

        self._basescan_key = env.get("BASESCAN_API_KEY")
        self._cost_unit = (cost.get("unit") or "USDC").upper()

    # ------------------------------------------------------------------
    # ChannelAdapter contract

    def call(self, model: str, mode: Mode, inputs: dict[str, Any]) -> CallResult:
        cost_before = self.get_cost_baseline()
        t0 = time.perf_counter()

        kwargs: dict[str, Any] = {
            "model": model,
            "duration_seconds": int(inputs.get("duration_s", 5)),
        }
        if mode == "i2v":
            kwargs["prompt"] = inputs["prompt_i2v"]
            kwargs["image_url"] = inputs["image_url"]
        else:
            kwargs["prompt"] = inputs["prompt_t2v"]

        try:
            resp = self.client.generate(**kwargs)
        except self.api_error_cls as e:
            elapsed = time.perf_counter() - t0
            response_body = getattr(e, "response", {}) or {}
            status_code = getattr(e, "status_code", 0) or 0
            kind = "server" if 500 <= status_code < 600 else "param"
            err = AdapterError(str(e), status_code=status_code, response=response_body, kind=kind)
            cost_after = self.get_cost_baseline()
            return CallResult(
                model=model,
                mode=mode,
                status=f"FAIL_{status_code or 'ERR'}",
                elapsed_s=round(elapsed, 2),
                capability=self.classify_capability(err, mode),
                error={"status_code": status_code, "message": str(e), "response": response_body},
                cost_before=cost_before,
                cost_after=cost_after,
                cost_delta=cost_after.value - cost_before.value,
            )
        except self.payment_error_cls as e:
            elapsed = time.perf_counter() - t0
            err = AdapterError(f"PaymentError: {e}", kind="quota")
            cost_after = self.get_cost_baseline()
            return CallResult(
                model=model,
                mode=mode,
                status="FAIL_PAYMENT",
                elapsed_s=round(elapsed, 2),
                capability=CapabilityHint.UNKNOWN,
                error={"message": str(e)},
                cost_before=cost_before,
                cost_after=cost_after,
                cost_delta=cost_after.value - cost_before.value,
            )

        elapsed = time.perf_counter() - t0
        raw = _response_to_dict(resp)
        video_url = _extract_video_url(raw)
        tx_ref = _extract_tx_hash(raw)
        cost_after = self.get_cost_baseline()

        return CallResult(
            model=model,
            mode=mode,
            status="OK",
            elapsed_s=round(elapsed, 2),
            capability=CapabilityHint.SUPPORTED,
            video_url=video_url,
            raw_response=raw,
            cost_before=cost_before,
            cost_after=cost_after,
            cost_delta=cost_after.value - cost_before.value,
            tx_ref=tx_ref,
        )

    def get_cost_baseline(self) -> CostBaseline:
        # SOP §5.1: on-chain truth first, SDK cache only as fallback.
        if self._wallet_addr:
            balance = self._fetch_base_rpc_usdc(self._wallet_addr)
            if balance is not None:
                return CostBaseline(
                    value=balance,
                    unit="USDC",
                    source="base_rpc",
                    ref=self._wallet_addr,
                    fetched_at=_now_iso(),
                )

        if hasattr(self.client, "get_balance"):
            try:
                bal = self.client.get_balance()
                return CostBaseline(
                    value=Decimal(str(bal)),
                    unit=self._cost_unit,
                    source="sdk_fallback",
                    ref=self._wallet_addr,
                    fetched_at=_now_iso(),
                )
            except Exception:
                pass

        return CostBaseline(
            value=Decimal("0"),
            unit=self._cost_unit,
            source="unavailable",
            ref=self._wallet_addr,
            fetched_at=_now_iso(),
        )

    # ------------------------------------------------------------------
    # Internals

    def _fetch_base_rpc_usdc(self, wallet: str) -> Optional[Decimal]:
        address = wallet.lower().removeprefix("0x")
        data = ERC20_BALANCE_OF_SELECTOR + address.rjust(64, "0")
        payload = {
            "jsonrpc": "2.0",
            "method": "eth_call",
            "params": [
                {"to": USDC_BASE_CONTRACT, "data": data},
                "latest",
            ],
            "id": 1,
        }
        req = urllib.request.Request(
            BASE_RPC_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "video-channel-eval/0.1",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                response = json.loads(r.read().decode())
        except Exception:
            return None
        raw = response.get("result")
        if not isinstance(raw, str) or not raw.startswith("0x"):
            return None
        try:
            return Decimal(int(raw, 16)) / (Decimal(10) ** USDC_DECIMALS)
        except Exception:
            return None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _response_to_dict(resp: Any) -> dict[str, Any]:
    if isinstance(resp, dict):
        return resp
    for attr in ("model_dump", "dict"):
        if hasattr(resp, attr):
            try:
                return getattr(resp, attr)()
            except Exception:
                pass
    try:
        return dict(resp.__dict__)
    except Exception:
        return {"repr": repr(resp)}


def _extract_video_url(raw: dict[str, Any]) -> Optional[str]:
    for k in ("url", "video_url"):
        if raw.get(k):
            return raw[k]
    data = raw.get("data")
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            return first.get("url") or first.get("video_url")
    return None


def _extract_tx_hash(raw: dict[str, Any]) -> Optional[str]:
    for k in ("txHash", "tx_hash", "transaction_hash"):
        if raw.get(k):
            return raw[k]
    return None

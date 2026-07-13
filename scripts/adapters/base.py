"""Abstract base for video-generation channel adapters.

See SOP §2.2 for the interface contract that run_matrix.py depends on.
Each channel implementation (wallet_x402, future api_key_bearer, ...) must
subclass ChannelAdapter and implement `call` + `get_cost_baseline`. The
default `classify_capability` covers the keyword patterns in SOP §1.2.2;
override only if a channel returns errors that don't match.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Mapping, Optional


Mode = Literal["i2v", "t2v"]


class CapabilityHint(str, Enum):
    """Per-cell capability classification, see SOP §1.2.2."""

    SUPPORTED = "SUPPORTED"
    NOT_ALLOWED = "NOT_ALLOWED"
    ONLY_I2V = "ONLY_I2V"
    ONLY_T2V = "ONLY_T2V"
    PARAM_ERROR = "PARAM_ERROR"
    RETRY = "RETRY"
    UNKNOWN = "UNKNOWN"


class AdapterError(Exception):
    """Unified failure raised by adapter.call().

    `kind` groups failures into 'network' | 'auth' | 'quota' | 'server' |
    'param' so callers don't need to interpret HTTP codes. `response`
    keeps the channel's raw error body for classify_capability and
    forensic logging.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 0,
        response: Optional[dict[str, Any]] = None,
        kind: str = "server",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = response or {}
        self.kind = kind


@dataclass
class CostBaseline:
    """Authoritative cost snapshot used to compute per-cell delta."""

    value: Decimal
    unit: str
    source: str
    ref: Optional[str] = None
    fetched_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": str(self.value),
            "unit": self.unit,
            "source": self.source,
            "ref": self.ref,
            "fetched_at": self.fetched_at,
        }


@dataclass
class CallResult:
    model: str
    mode: Mode
    status: str
    elapsed_s: float
    capability: CapabilityHint
    video_url: Optional[str] = None
    raw_response: dict[str, Any] = field(default_factory=dict)
    error: Optional[dict[str, Any]] = None
    cost_before: Optional[CostBaseline] = None
    cost_after: Optional[CostBaseline] = None
    cost_delta: Optional[Decimal] = None
    tx_ref: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["capability"] = self.capability.value
        d["cost_before"] = self.cost_before.to_dict() if self.cost_before else None
        d["cost_after"] = self.cost_after.to_dict() if self.cost_after else None
        d["cost_delta"] = str(self.cost_delta) if self.cost_delta is not None else None
        return d


# Keyword patterns from SOP §1.2.2; matched case-insensitively against the
# concatenated error message + serialized response body.
_ONLY_T2V_HINTS = (
    "image not supported",
    "unknown param image_url",
    "image_url not supported",
    "does not support image",
)
_ONLY_I2V_HINTS = (
    "image_required",
    "image_url is required",
    "image is required",
    "missing image_url",
)


class ChannelAdapter(ABC):
    """Contract every channel must satisfy.

    Subclass and implement `call` + `get_cost_baseline`. Override
    `classify_capability` only if your channel's error messages don't
    match the SOP §1.2.2 keyword table.
    """

    def __init__(self, channel_cfg: dict[str, Any], env: Mapping[str, str]) -> None:
        self.channel_cfg = channel_cfg
        self.env = env

    @abstractmethod
    def call(self, model: str, mode: Mode, inputs: dict[str, Any]) -> CallResult:
        """Run a single video-generation cell. Must return a CallResult even
        on failure (with capability set appropriately). Raises only for
        programming errors, not for channel-side failures."""

    @abstractmethod
    def get_cost_baseline(self) -> CostBaseline:
        """Authoritative cost snapshot. wallet → on-chain balance;
        api_key → billing API or estimate. SDK-cached values are forbidden
        unless explicitly marked source='sdk_fallback' (SOP §5.1)."""

    def classify_capability(self, err: AdapterError, mode: Mode) -> CapabilityHint:
        haystack = f"{err} {json.dumps(err.response, default=str)}".lower()

        if "not allowed for this api key" in haystack or "not found or not published" in haystack:
            return CapabilityHint.NOT_ALLOWED
        if mode == "i2v" and any(h in haystack for h in _ONLY_T2V_HINTS):
            return CapabilityHint.ONLY_T2V
        if mode == "t2v" and any(h in haystack for h in _ONLY_I2V_HINTS):
            return CapabilityHint.ONLY_I2V

        if "policyviolation" in haystack or "policy violation" in haystack:
            return CapabilityHint.PARAM_ERROR
        if "sensitivecontentdetected" in haystack or "sensitive content" in haystack:
            return CapabilityHint.PARAM_ERROR
        if "copyright restrictions" in haystack:
            return CapabilityHint.PARAM_ERROR

        if 500 <= err.status_code < 600 or err.kind in {"server", "network"}:
            return CapabilityHint.RETRY
        if 400 <= err.status_code < 500:
            return CapabilityHint.PARAM_ERROR
        return CapabilityHint.UNKNOWN


def adapter_from_channel_yaml(channel_yaml_path: Path, env: Optional[Mapping[str, str]] = None) -> ChannelAdapter:
    """Factory: load channel.yaml and dispatch.

    Dispatch order:
    1. If channel.adapter_class is set (e.g. "kuaizi_api"), import
       scripts/adapters/<adapter_class>.py and instantiate its
       <CamelCase>Adapter class. This is the recommended path for
       api_key channels — each channel ships its own adapter file.
    2. Otherwise dispatch by auth.mode: wallet → WalletX402Adapter;
       api_key without adapter_class → NotImplementedError (you must
       set adapter_class).

    Imports adapter implementations lazily so missing optional SDKs
    don't break import of this module.
    """
    import os
    import importlib
    try:
        import yaml
        cfg = yaml.safe_load(Path(channel_yaml_path).read_text())
    except ImportError:
        from yaml_compat import safe_load
        cfg = safe_load(Path(channel_yaml_path).read_text())
    if env is None:
        env = os.environ

    adapter_class = cfg.get("adapter_class")
    if adapter_class:
        try:
            mod = importlib.import_module(f".{adapter_class}", package=__package__)
        except ImportError as e:
            raise RuntimeError(
                f"adapter_class={adapter_class!r} not found at scripts/adapters/{adapter_class}.py"
            ) from e
        camel = "".join(p.capitalize() for p in adapter_class.split("_")) + "Adapter"
        klass = getattr(mod, camel, None)
        if klass is None:
            raise RuntimeError(
                f"Expected class {camel} in scripts/adapters/{adapter_class}.py"
            )
        return klass(cfg, env)

    auth_mode = (cfg.get("auth") or {}).get("mode")
    if auth_mode == "wallet":
        from .wallet_x402 import WalletX402Adapter
        return WalletX402Adapter(cfg, env)
    if auth_mode == "api_key":
        raise NotImplementedError(
            "api_key channel needs an explicit adapter_class field in channel.yaml. "
            "See scripts/adapters/kuaizi_api.py for an example."
        )
    raise ValueError(f"Unknown auth.mode: {auth_mode!r} (expected 'wallet' or 'api_key')")

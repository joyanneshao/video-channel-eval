"""Kuaizi (筷子科技) lizhen-video-2.0 adapter.

Authentication: custom `ApiKey: <key>` header (NOT standard Bearer).
Endpoints (POST JSON):
  POST <base_url>/create  → returns {data: {task_id}}
  POST <base_url>/status  → returns {data: {task_id, status, ...download fields when succeeded}}

Two-step async: submit then poll. Poll every 10s, total wait up to 300s
(matches SOP §3.1.4 and the doc's "总耗时 60-300s"). The channel's
`models` list is treated as the `mode` string ("fast" or "pro") since
Kuaizi distinguishes capability by mode rather than per-model id.

Doc reference: 筷子科技AI开放平台:丽帧视频模型2.0接口文档 (textutil dump
in /tmp/kz_video_api.txt).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping, Optional

from .base import (
    AdapterError,
    CallResult,
    CapabilityHint,
    ChannelAdapter,
    CostBaseline,
    Mode,
)


DEFAULT_POLL_INTERVAL_S = 10
DEFAULT_TIMEOUT_S = 300


class KuaiziApiAdapter(ChannelAdapter):
    def __init__(self, channel_cfg: dict[str, Any], env: Mapping[str, str]) -> None:
        super().__init__(channel_cfg, env)
        auth = channel_cfg.get("auth") or {}
        key_env = auth.get("key_env") or "KUAIZI_API_KEY"
        api_key = env.get(key_env)
        if not api_key:
            raise AdapterError(
                f"{key_env} not set in environment (load via .env in reports/<…>/)",
                kind="auth",
            )
        base_url = auth.get("base_url")
        if not base_url:
            raise AdapterError("auth.base_url is required for api_key channels", kind="auth")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._extra = channel_cfg.get("extra_params") or {}
        self._poll_interval = int(self._extra.pop("_poll_interval_s", DEFAULT_POLL_INTERVAL_S))
        self._timeout = int(self._extra.pop("_timeout_s", DEFAULT_TIMEOUT_S))

    # ------------------------------------------------------------------
    # ChannelAdapter contract

    def call(self, model: str, mode: Mode, inputs: dict[str, Any]) -> CallResult:
        # In Kuaizi the `model` field carries mode ("fast" or "pro").
        kz_mode = model
        if kz_mode not in {"fast", "pro"}:
            raise AdapterError(
                f"Kuaizi expects model to be 'fast' or 'pro', got {kz_mode!r}",
                kind="param",
            )

        cost_before = self.get_cost_baseline()
        t0 = time.perf_counter()

        body: dict[str, Any] = {
            "prompt": inputs["prompt_i2v"] if mode == "i2v" else inputs["prompt_t2v"],
            "mode": kz_mode,
            "generation_type": "video",
            "duration": int(inputs.get("duration_s", 5)),
        }
        # i2v: pass caller-supplied images when present so role/input_type
        # variants such as first_frame can be probed without adapter edits.
        if mode == "i2v":
            body["images"] = inputs.get("images") or [
                {
                    "url": inputs["image_url"],
                    "role": self._extra.get("_image_role", "reference_image"),
                }
            ]
            body["input_type"] = self._extra.get("input_type", "reference")
        # Channel-level overrides (resolution / ratio / generate_audio / seed)
        for k, v in self._extra.items():
            body.setdefault(k, v)

        # 1. Submit
        try:
            create_resp = self._post("/create", body)
        except AdapterError as e:
            elapsed = time.perf_counter() - t0
            return self._fail_result(model, mode, e, elapsed, cost_before)

        if create_resp.get("code") != 0:
            elapsed = time.perf_counter() - t0
            err = AdapterError(
                f"create.code={create_resp.get('code')} message={create_resp.get('message')!r}",
                status_code=int(create_resp.get("code") or 0),
                response=create_resp,
                kind="param",
            )
            return self._fail_result(model, mode, err, elapsed, cost_before)

        task_id = ((create_resp.get("data") or {}).get("task_id"))
        if not task_id:
            elapsed = time.perf_counter() - t0
            err = AdapterError(
                "create returned no task_id",
                status_code=0,
                response=create_resp,
                kind="server",
            )
            return self._fail_result(model, mode, err, elapsed, cost_before)

        # 2. Poll
        deadline = time.perf_counter() + self._timeout
        last_status: dict[str, Any] = {}
        while time.perf_counter() < deadline:
            time.sleep(self._poll_interval)
            try:
                status_resp = self._post("/status", {"task_id": task_id})
            except AdapterError as e:
                # Transient poll failure: keep going until deadline
                last_status = {"poll_error": str(e)}
                continue
            last_status = status_resp
            data = status_resp.get("data") or {}
            s = data.get("status")
            if s == "succeeded":
                elapsed = time.perf_counter() - t0
                cost_after = self.get_cost_baseline()
                return CallResult(
                    model=model,
                    mode=mode,
                    status="OK",
                    elapsed_s=round(elapsed, 2),
                    capability=CapabilityHint.SUPPORTED,
                    video_url=_extract_video_url(data),
                    raw_response=status_resp,
                    cost_before=cost_before,
                    cost_after=cost_after,
                    cost_delta=cost_after.value - cost_before.value,
                    tx_ref=task_id,
                )
            if s == "failed":
                elapsed = time.perf_counter() - t0
                err = AdapterError(
                    f"task failed: {data.get('fail_reason') or 'unknown'}",
                    status_code=int(status_resp.get("code") or 0),
                    response=status_resp,
                    kind="server",
                )
                return self._fail_result(model, mode, err, elapsed, cost_before)

        elapsed = time.perf_counter() - t0
        err = AdapterError(
            f"poll timeout after {self._timeout}s (last status: {last_status})",
            status_code=0,
            response=last_status,
            kind="server",
        )
        return self._fail_result(model, mode, err, elapsed, cost_before)

    def get_cost_baseline(self) -> CostBaseline:
        # Kuaizi has no public billing API in the doc and no on-chain
        # settlement. Cost is measured by post-call diff using
        # completion_tokens / total_tokens reported in /status.
        # Baseline is therefore zero, deltas come from token counts.
        return CostBaseline(
            value=Decimal("0"),
            unit="tokens",
            source="unavailable",
            ref=None,
            fetched_at=_now_iso(),
        )

    # ------------------------------------------------------------------
    # Internals

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        url = self._base_url + path
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "ApiKey": self._api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read().decode("utf-8", errors="replace")
                status_code = r.status
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
            try:
                resp = json.loads(raw)
            except json.JSONDecodeError:
                resp = {"raw": raw}
            raise AdapterError(
                f"HTTP {e.code} from {path}",
                status_code=e.code,
                response=resp,
                kind="server" if 500 <= e.code < 600 else "param",
            )
        except urllib.error.URLError as e:
            raise AdapterError(
                f"network error contacting {path}: {e}",
                status_code=0,
                response={"reason": str(e)},
                kind="network",
            )
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise AdapterError(
                f"non-JSON response from {path}",
                status_code=status_code,
                response={"raw": raw},
                kind="server",
            ) from e

    def _fail_result(
        self,
        model: str,
        mode: Mode,
        err: AdapterError,
        elapsed: float,
        cost_before: CostBaseline,
    ) -> CallResult:
        cost_after = self.get_cost_baseline()
        return CallResult(
            model=model,
            mode=mode,
            status=f"FAIL_{err.status_code or 'ERR'}",
            elapsed_s=round(elapsed, 2),
            capability=self.classify_capability(err, mode),
            error={
                "status_code": err.status_code,
                "kind": err.kind,
                "message": str(err),
                "response": err.response,
            },
            cost_before=cost_before,
            cost_after=cost_after,
            cost_delta=cost_after.value - cost_before.value,
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_video_url(data: dict[str, Any]) -> Optional[str]:
    # Confirmed via live /status probe (kuaizi-lizhen_2026-05-21 smoke):
    # succeeded responses put the download in data.video_url (a regular
    # https URL valid for 24h per docs). Fall back to other common keys
    # in case other modes return differently.
    for k in ("video_url", "url", "download_url", "result_url", "output_url"):
        v = data.get(k)
        if isinstance(v, str) and v:
            return v
    out = data.get("output") or data.get("result") or data.get("data")
    if isinstance(out, dict):
        for k in ("video_url", "url", "download_url"):
            v = out.get(k)
            if isinstance(v, str) and v:
                return v
    if isinstance(out, list) and out:
        first = out[0]
        if isinstance(first, dict):
            for k in ("video_url", "url", "download_url"):
                v = first.get(k)
                if isinstance(v, str) and v:
                    return v
    return None

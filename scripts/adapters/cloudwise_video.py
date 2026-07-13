"""Cloudwise unified video generation adapter.

Authentication: standard `Authorization: Bearer <key>` header.
Endpoints:
  POST <base_url>                       -> returns task id
  GET  <retrieve_url_template>{task_id} -> returns status, video URL, usage

Cloudwise does not expose a public balance/billing endpoint in the docs.
For successful calls we therefore record `usage.costs` from the retrieve
response as the per-call delta, and keep the full raw response for later
backend reconciliation.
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
DEFAULT_TIMEOUT_S = 420


class CloudwiseVideoAdapter(ChannelAdapter):
    def __init__(self, channel_cfg: dict[str, Any], env: Mapping[str, str]) -> None:
        super().__init__(channel_cfg, env)
        auth = channel_cfg.get("auth") or {}
        key_env = auth.get("key_env") or "CLOUDWISE_API_KEY"
        api_key = env.get(key_env)
        if not api_key:
            raise AdapterError(f"{key_env} not set in reports/<...>/.env", kind="auth")

        base_url = auth.get("base_url")
        if not base_url:
            raise AdapterError("auth.base_url is required", kind="auth")

        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._extra = dict(channel_cfg.get("extra_params") or {})
        self._retrieve_url_template = self._extra.pop(
            "_retrieve_url_template",
            "https://api.cloudwise.ai/api/v1/video-generation/video-content/{task_id}",
        )
        self._poll_interval = int(self._extra.pop("_poll_interval_s", DEFAULT_POLL_INTERVAL_S))
        self._timeout = int(self._extra.pop("_timeout_s", DEFAULT_TIMEOUT_S))
        self._accumulated_cost = Decimal("0")

    def call(self, model: str, mode: Mode, inputs: dict[str, Any]) -> CallResult:
        cost_before = self.get_cost_baseline()
        t0 = time.perf_counter()

        body: dict[str, Any] = {
            "model": model,
            "content": {
                "prompt": inputs["prompt_i2v"] if mode == "i2v" else inputs["prompt_t2v"],
            },
            "duration": int(inputs.get("duration_s", 5)),
        }
        if mode == "i2v":
            body["content"]["image_url"] = inputs["image_url"]

        for k, v in self._extra.items():
            if k.startswith("_"):
                continue
            body.setdefault(k, v)

        try:
            create_resp = self._post(self._base_url, body)
        except AdapterError as e:
            elapsed = time.perf_counter() - t0
            return self._fail_result(model, mode, e, elapsed, cost_before)

        if create_resp.get("success") is False:
            elapsed = time.perf_counter() - t0
            err = AdapterError(
                str(create_resp.get("error") or create_resp.get("message") or "submit failed"),
                status_code=400,
                response=create_resp,
                kind="param",
            )
            return self._fail_result(model, mode, err, elapsed, cost_before)

        task_id = _extract_task_id(create_resp)
        if not task_id:
            elapsed = time.perf_counter() - t0
            err = AdapterError(
                "submit returned no task id",
                status_code=0,
                response=create_resp,
                kind="server",
            )
            return self._fail_result(model, mode, err, elapsed, cost_before)

        deadline = time.perf_counter() + self._timeout
        last_resp: dict[str, Any] = create_resp
        while time.perf_counter() < deadline:
            time.sleep(self._poll_interval)
            try:
                status_resp = self._get(self._retrieve_url_template.format(task_id=task_id))
            except AdapterError as e:
                last_resp = {"poll_error": str(e), "response": e.response}
                continue

            last_resp = status_resp
            status = _status_text(status_resp)
            if status in {"completed", "complete", "succeeded", "succeed", "success"}:
                elapsed = time.perf_counter() - t0
                cost_delta = _extract_cost(status_resp)
                if cost_delta is not None:
                    self._accumulated_cost += cost_delta
                cost_after = CostBaseline(
                    value=self._accumulated_cost,
                    unit="USD",
                    source="response_usage",
                    ref=task_id,
                    fetched_at=_now_iso(),
                )
                return CallResult(
                    model=model,
                    mode=mode,
                    status="OK",
                    elapsed_s=round(elapsed, 2),
                    capability=CapabilityHint.SUPPORTED,
                    video_url=_extract_video_url(status_resp),
                    raw_response=status_resp,
                    cost_before=cost_before,
                    cost_after=cost_after,
                    cost_delta=cost_delta,
                    tx_ref=task_id,
                )
            if status in {"failed", "fail", "error", "cancelled", "canceled"} or status_resp.get("success") is False:
                elapsed = time.perf_counter() - t0
                err = AdapterError(
                    str(status_resp.get("error") or status_resp.get("message") or f"task {status}"),
                    status_code=400,
                    response=status_resp,
                    kind="param" if status_resp.get("success") is False else "server",
                )
                return self._fail_result(model, mode, err, elapsed, cost_before)

        elapsed = time.perf_counter() - t0
        err = AdapterError(
            f"poll timeout after {self._timeout}s",
            status_code=0,
            response=last_resp,
            kind="server",
        )
        return self._fail_result(model, mode, err, elapsed, cost_before)

    def get_cost_baseline(self) -> CostBaseline:
        return CostBaseline(
            value=self._accumulated_cost,
            unit="USD",
            source="response_usage_accumulated",
            ref=None,
            fetched_at=_now_iso(),
        )

    def _post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        return self._open_json(req)

    def _get(self, url: str) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self._api_key}"},
            method="GET",
        )
        return self._open_json(req)

    def _open_json(self, req: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8", errors="replace")
                status_code = r.status
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
            try:
                resp = json.loads(raw)
            except json.JSONDecodeError:
                resp = {"raw": raw}
            raise AdapterError(
                f"HTTP {e.code}",
                status_code=e.code,
                response=resp,
                kind="server" if 500 <= e.code < 600 else "param",
            )
        except urllib.error.URLError as e:
            raise AdapterError(
                f"network error: {e}",
                status_code=0,
                response={"reason": str(e)},
                kind="network",
            )

        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise AdapterError(
                "non-JSON response",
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


def _extract_task_id(resp: dict[str, Any]) -> Optional[str]:
    for key in ("task_id", "id", "taskId"):
        value = resp.get(key)
        if isinstance(value, str) and value:
            return value
    data = resp.get("data")
    if isinstance(data, dict):
        for key in ("task_id", "id", "taskId"):
            value = data.get(key)
            if isinstance(value, str) and value:
                return value
    return None


def _status_text(resp: dict[str, Any]) -> str:
    for key in ("taskStatus", "status", "task_status"):
        value = resp.get(key)
        if isinstance(value, str):
            return value.lower()
    data = resp.get("data")
    if isinstance(data, dict):
        for key in ("taskStatus", "status", "task_status"):
            value = data.get(key)
            if isinstance(value, str):
                return value.lower()
    return ""


def _extract_video_url(resp: dict[str, Any]) -> Optional[str]:
    for key in ("video_url", "videoUrl", "video", "result_url", "url"):
        value = resp.get(key)
        if isinstance(value, str) and value:
            return value
    for container_key in ("content", "data", "result", "output", "task_result"):
        nested = resp.get(container_key)
        if isinstance(nested, dict):
            found = _extract_video_url(nested)
            if found:
                return found
        if isinstance(nested, list):
            for item in nested:
                if isinstance(item, dict):
                    found = _extract_video_url(item)
                    if found:
                        return found
    videos = resp.get("videos")
    if isinstance(videos, list):
        for item in videos:
            if isinstance(item, dict):
                found = _extract_video_url(item)
                if found:
                    return found
            if isinstance(item, str) and item:
                return item
    return None


def _extract_cost(resp: dict[str, Any]) -> Optional[Decimal]:
    usage = resp.get("usage")
    if isinstance(usage, dict):
        for key in ("costs", "cost", "usd", "amount"):
            value = usage.get(key)
            if value is not None:
                try:
                    return Decimal(str(value))
                except Exception:
                    return None
    data = resp.get("data")
    if isinstance(data, dict):
        return _extract_cost(data)
    return None

"""
ThingsBoard REST API client for telemetry download.
"""
import logging
from typing import Any, Dict, List, Optional, Tuple, Union

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def get_auth_token(
    base_url: str,
    username: str,
    password: str,
    timeout: float = 30.0,
) -> str:
    url = f"{base_url.rstrip('/')}/api/auth/login"
    payload = {"username": username, "password": password}

    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, json=payload)

    response.raise_for_status()
    data = response.json()

    token = data.get("token")
    if not token:
        raise ValueError("ThingsBoard login response did not contain token")

    return token


def get_timeseries(
    base_url: str,
    token: str,
    device_id: str,
    keys: Optional[List[str]] = None,
    start_ts: Optional[int] = None,
    end_ts: Optional[int] = None,
    interval_ms: int = 0,
    limit: int = 10000,
    timeout: float = 30.0,
) -> Dict[str, List[Dict[str, Any]]]:

    base = base_url.rstrip("/")
    url = f"{base}/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries"

    headers = {
        "X-Authorization": f"Bearer {token}"
    }

    # ✅ SAFE PARAMS BUILDING
    params: Dict[str, Any] = {
        "limit": limit,
    }

    if keys:
        params["keys"] = ",".join(keys)

    if start_ts is not None:
        params["startTs"] = start_ts

    if end_ts is not None:
        params["endTs"] = end_ts

    # ✅ IMPORTANT FIX
    # Only include interval if > 0
    if interval_ms and interval_ms > 0:
        params["interval"] = interval_ms
        params["agg"] = "AVG"   # aggregation required when interval is used
    else:
        params["agg"] = "NONE"  # raw data (NO interval)

    # ❌ Removed:
    # - orderBy
    # - interval=0

    logger.info(f"[TB] URL: {url}")
    logger.info(f"[TB] PARAMS: {params}")

    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, params=params, headers=headers)

        # 🔥 Log actual TB error (VERY IMPORTANT)
        if response.status_code != 200:
            logger.error(f"[TB ERROR] {response.status_code} - {response.text}")

        response.raise_for_status()

        data = response.json()

    return data


def get_timeseries_paginated(
    base_url: str,
    token: str,
    device_id: str,
    key: str,
    start_ts: int,
    end_ts: int,
    page_limit: int = 10000,
    timeout: float = 30.0,
    max_pages: int = 200,
) -> List[Dict[str, Any]]:
    """
    Fetch raw ThingsBoard timeseries across multiple pages.

    This method paginates backwards in time using endTs so large windows are
    not truncated by the API limit. Returned rows are deduplicated by ts and
    sorted in ascending timestamp order.
    """
    if start_ts >= end_ts:
        return []

    current_end = end_ts
    seen_ts: set[int] = set()
    points: List[Dict[str, Any]] = []
    pages = 0

    while current_end >= start_ts and pages < max_pages:
        data = get_timeseries(
            base_url=base_url,
            token=token,
            device_id=device_id,
            keys=[key],
            start_ts=start_ts,
            end_ts=current_end,
            interval_ms=0,
            limit=page_limit,
            timeout=timeout,
        )
        series = data.get(key) or []
        if not series:
            break

        min_ts_in_page: Optional[int] = None
        added_in_page = 0
        for row in series:
            ts_raw = row.get("ts")
            if not isinstance(ts_raw, (int, float)):
                continue
            ts_int = int(ts_raw)
            if min_ts_in_page is None or ts_int < min_ts_in_page:
                min_ts_in_page = ts_int
            if ts_int in seen_ts:
                continue
            seen_ts.add(ts_int)
            points.append({"ts": ts_int, "value": row.get("value")})
            added_in_page += 1

        pages += 1
        if min_ts_in_page is None:
            break
        if min_ts_in_page <= start_ts:
            break
        if added_in_page == 0:
            # Safety break to avoid infinite loops if API repeats same rows.
            break

        current_end = min_ts_in_page - 1

    if pages >= max_pages:
        logger.warning(
            "ThingsBoard pagination reached max_pages=%s for device=%s key=%s range=%s..%s",
            max_pages,
            device_id,
            key,
            start_ts,
            end_ts,
        )

    points.sort(key=lambda x: int(x.get("ts", 0)))
    return points


def get_device_name(
    base_url: str,
    token: str,
    device_id: str,
    timeout: float = 30.0,
) -> str:
    base = base_url.rstrip("/")
    url = f"{base}/api/device/{device_id}"
    headers = {"X-Authorization": f"Bearer {token}"}

    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, headers=headers)

    response.raise_for_status()
    data = response.json()

    name = data.get("name")
    return str(name) if name else device_id


def get_device_info(
    base_url: str,
    token: str,
    device_id: str,
    timeout: float = 30.0,
) -> Dict[str, str]:
    """
    Return device identity fields from ThingsBoard.
    Falls back to device_id when values are missing.
    """
    base = base_url.rstrip("/")
    url = f"{base}/api/device/{device_id}"
    headers = {"X-Authorization": f"Bearer {token}"}

    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, headers=headers)

    response.raise_for_status()
    data = response.json()

    name = str(data.get("name")) if data.get("name") else device_id
    label = str(data.get("label")) if data.get("label") else ""
    return {"name": name, "label": label}


def get_device_names(
    base_url: str,
    username: str,
    password: str,
    device_ids: List[str],
    timeout: float = 30.0,
) -> Dict[str, str]:

    if not device_ids:
        return {}

    jwt_token = get_auth_token(base_url, username, password, timeout)
    out: Dict[str, str] = {}

    for did in device_ids:
        try:
            out[did] = get_device_name(base_url, jwt_token, did, timeout=timeout)
        except Exception as e:
            logger.warning(f"Device name fetch failed for {did}: {e}")
            out[did] = did

    return out


def set_device_server_attributes(
    base_url: str,
    token: str,
    device_id: str,
    attributes: Dict[str, Any],
    timeout: float = 30.0,
) -> None:

    base = base_url.rstrip("/")
    url = f"{base}/api/plugins/telemetry/DEVICE/{device_id}/attributes/SERVER_SCOPE"

    headers = {"X-Authorization": f"Bearer {token}"}

    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, json=attributes, headers=headers)

    response.raise_for_status()


def set_devices_inactivity_timeout(
    base_url: str,
    username: str,
    password: str,
    device_ids: List[str],
    timeout_seconds: float,
    timeout: float = 30.0,
) -> List[Tuple[str, Optional[str]]]:

    if not device_ids or timeout_seconds <= 0:
        return []

    jwt_token = get_auth_token(base_url, username, password, timeout)
    inactivity_ms = int(timeout_seconds * 1000)

    results: List[Tuple[str, Optional[str]]] = []

    for device_id in device_ids:
        try:
            set_device_server_attributes(
                base_url=base_url,
                token=jwt_token,
                device_id=device_id,
                attributes={"inactivityTimeout": inactivity_ms},
                timeout=timeout,
            )
            results.append((device_id, None))

        except Exception as e:
            msg = str(e)
            results.append((device_id, msg))
            logger.warning(f"Failed for {device_id}: {msg}")

    return results


def fetch_telemetry_for_download(
    device_ids: Optional[List[str]] = None,
    keys: Optional[List[str]] = None,
    start_ts: Optional[int] = None,
    end_ts: Optional[int] = None,
    interval_ms: int = 0,
    limit: int = 10000,
) -> Union[
    Dict[str, List[Dict[str, Any]]],
    List[Tuple[str, Dict[str, List[Dict[str, Any]]]]],
]:

    settings = get_settings()
    cfg = settings.thingsboard_download

    if not cfg.base_url or not cfg.username or not cfg.password:
        raise ValueError("ThingsBoard not configured")

    token = get_auth_token(
        cfg.base_url, cfg.username, cfg.password, cfg.timeout_seconds
    )

    effective_device_ids = device_ids if device_ids else cfg.device_ids

    if effective_device_ids:
        result = []
        for did in effective_device_ids:
            data = get_timeseries(
                base_url=cfg.base_url,
                token=token,
                device_id=did,
                keys=keys,
                start_ts=start_ts,
                end_ts=end_ts,
                interval_ms=interval_ms,
                limit=limit,
                timeout=cfg.timeout_seconds,
            )
            result.append((did, data))
        return result

    if not cfg.device_id:
        raise ValueError("Device ID missing")

    return get_timeseries(
        base_url=cfg.base_url,
        token=token,
        device_id=cfg.device_id,
        keys=keys,
        start_ts=start_ts,
        end_ts=end_ts,
        interval_ms=interval_ms,
        limit=limit,
        timeout=cfg.timeout_seconds,
    )
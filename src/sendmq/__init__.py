"""Synchronous client for the SendMQ HTTP API."""

from __future__ import annotations

import ipaddress
import json
import math
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

__all__ = ["APIError", "Client", "ProtocolError"]

_MAX_RESPONSE = 4 * 1024 * 1024
_RESOURCE_ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")


class ProtocolError(Exception):
    """The server returned a response outside the SDK contract."""


class APIError(Exception):
    """A non-success response, with the HTTP status and machine-readable code."""

    def __init__(self, status: int, code: str | None, request_id: str | None):
        super().__init__(f"SendMQ request failed (HTTP {status})")
        self.status = status
        self.code = code
        self.request_id = request_id


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _origin(value: str) -> str:
    if any(ord(char) < 33 or ord(char) == 127 for char in value) or "\\" in value:
        raise ValueError("base_url must be an HTTP(S) origin")
    base = urlsplit(value)
    if (not base.hostname or base.username is not None or base.password is not None
            or base.path not in ("", "/") or "?" in value or "#" in value
            or base.port == 0):
        raise ValueError("base_url must be an HTTP(S) origin")
    if base.scheme == "https":
        return value.rstrip("/")
    if base.scheme == "http":
        try:
            if ipaddress.ip_address(base.hostname).is_loopback:
                return value.rstrip("/")
        except ValueError:
            pass
    raise ValueError("use HTTPS or an explicit loopback HTTP address")


def _token(value: str) -> bool:
    return bool(value and all(33 <= ord(char) <= 126 for char in value))


def _resource(value: str) -> str:
    if not _RESOURCE_ID.fullmatch(value):
        raise ValueError("invalid SendMQ resource ID")
    return value


class Client:
    """A client with a per-request socket timeout and no automatic redirects or retries."""

    def __init__(self, api_key: str, base_url: str = "https://sendmq.com", *, timeout: float = 30):
        if not _token(api_key):
            raise ValueError("invalid SendMQ API key")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")
        self._api_key = api_key
        self._base_url = _origin(base_url)
        self._timeout = timeout
        self._opener = build_opener(_NoRedirects)

    def create_job(self, job: dict, *, idempotency_key: str | None = None) -> dict:
        return self._request("POST", "/v1/jobs", body=job, key=idempotency_key)

    def get_job(self, job_id: str) -> dict:
        return self._request("GET", f"/v1/jobs/{_resource(job_id)}")

    def list_jobs(self, *, tag=None, status=None, queue=None, before=None, limit=None) -> dict:
        return self._request("GET", "/v1/jobs", query={
            "tag": tag, "status": status, "queue": queue, "before": before, "limit": limit,
        })

    def retry_job(self, job_id: str) -> dict:
        return self._request("POST", f"/v1/jobs/{_resource(job_id)}/retry")

    def publish_webhook(self, event: dict, *, idempotency_key: str | None = None) -> dict:
        return self._request("POST", "/v1/webhooks/deliver", body=event, key=idempotency_key)

    def create_schedule(self, schedule: dict) -> dict:
        return self._request("POST", "/v1/schedules", body=schedule)

    def get_schedule(self, schedule_id: str) -> dict:
        return self._request("GET", f"/v1/schedules/{_resource(schedule_id)}")

    def _request(self, method, path, *, body=None, query=None, key=None) -> dict:
        headers = {"Authorization": f"Bearer {self._api_key}", "Accept": "application/json"}
        if key is not None:
            if len(key) > 255 or not _token(key):
                raise ValueError("invalid Idempotency-Key")
            headers["Idempotency-Key"] = key
        data = None
        if body is not None:
            data = json.dumps(body, allow_nan=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        params = urlencode({name: value for name, value in (query or {}).items() if value is not None})
        request = Request(self._base_url + path + ("?" + params if params else ""), data, headers, method=method)
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                result = _read_object(response)
                if result is None:
                    raise ProtocolError("SendMQ returned an invalid JSON object")
                return result
        except HTTPError as error:
            with error:
                result = _read_object(error) or {}
                info = result.get("error")
                code = info.get("code") if isinstance(info, dict) else None
                failure = APIError(error.code, code if isinstance(code, str) else None,
                                   error.headers.get("X-Request-Id"))
            raise failure from None


def _read_object(response) -> dict | None:
    data = response.read(_MAX_RESPONSE + 1)
    if len(data) > _MAX_RESPONSE:
        return None
    try:
        result = json.loads(data)
    except (ValueError, RecursionError):
        return None
    return result if isinstance(result, dict) else None

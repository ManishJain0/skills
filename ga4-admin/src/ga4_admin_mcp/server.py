import json
import os
import re
from urllib.parse import quote

import google.auth
import requests
from google.auth.transport.requests import AuthorizedSession
from mcp.server.fastmcp import FastMCP

DISCOVERY_URL = "https://analyticsadmin.googleapis.com/$discovery/rest?version=v1alpha"
SCOPE = "https://www.googleapis.com/auth/analytics.edit"
SCHEMA_PREFIX = "GoogleAnalyticsAdminV1alpha"
DESTRUCTIVE = {"delete", "archive", "cancel", "submitUserDeletion", "acknowledgeUserDataCollection"}
PARAM_KEYS = ("location", "required", "type", "format", "pattern", "enum", "description")
LEAF_KEYS = ("type", "format", "enum", "enumDescriptions", "readOnly", "description")
MAX_DEPTH = 3
UNFILTERED = {"accounts.searchChangeHistoryEvents"}

creds, _ = google.auth.default(scopes=[SCOPE])
session = AuthorizedSession(creds)

response = requests.get(DISCOVERY_URL, timeout=60)
response.raise_for_status()
doc = response.json()
SCHEMAS = doc["schemas"]
ALLOWED = {p.strip() for p in os.environ.get("GA4_ADMIN_ALLOWED_PROPERTIES", "").split(",") if p.strip()}


def _index(resources: dict) -> dict:
    methods = {}
    for resource in resources.values():
        for m in resource.get("methods", {}).values():
            key = m["id"].removeprefix("analyticsadmin.")
            if ".accessBindings." not in key:
                methods[key] = m
        methods |= _index(resource.get("resources", {}))
    return methods


METHODS = _index(doc["resources"])

mcp = FastMCP("ga4-admin")


def _error(status: str, message: str) -> dict:
    return {"ok": False, "error": {"status": status, "message": message}}


def _short(ref: str) -> str:
    return ref.removeprefix(SCHEMA_PREFIX)


def _destructive(method: str) -> bool:
    return method.rsplit(".", 1)[-1] in DESTRUCTIVE


def _summary(description: str) -> str:
    head, sep, _ = description.partition(". ")
    return (head + sep.strip())[:200]


def _expand(schema: dict, depth: int = 0, seen: tuple = ()) -> dict:
    if "$ref" in schema:
        ref = schema["$ref"]
        if depth >= MAX_DEPTH or ref in seen:
            return {"$ref": _short(ref)}
        return _expand(SCHEMAS[ref], depth, seen + (ref,))
    if schema.get("type") == "array":
        return {"type": "array", "items": _expand(schema["items"], depth, seen)}
    if "properties" in schema:
        return {
            "type": "object",
            "properties": {k: _expand(v, depth + 1, seen) for k, v in schema["properties"].items()},
        }
    return {k: schema[k] for k in LEAF_KEYS if k in schema}


@mcp.tool()
def list_methods(filter: str = "") -> list[dict]:
    """List GA4 Admin API methods (optionally filtered). Start here."""
    return [
        {
            "method": key,
            "http": m["httpMethod"],
            "destructive": _destructive(key),
            "summary": _summary(m.get("description", "")),
        }
        for key, m in sorted(METHODS.items())
        if filter.lower() in key.lower()
    ]


@mcp.tool()
def describe_method(method: str) -> dict:
    """Show parameters and request schema for one method. Call before `call`."""
    if method not in METHODS:
        last = method.rsplit(".", 1)[-1]
        matches = sorted((k for k in METHODS if last in k), key=lambda k: (not k.endswith(f".{last}"), k))
        return _error("INVALID_ARGUMENT", f"unknown method {method!r}; suggestions: {', '.join(matches[:10])}")
    m = METHODS[method]
    result = {
        "method": method,
        "http": m["httpMethod"],
        "path": m["path"],
        "destructive": _destructive(method),
        "description": m.get("description", ""),
        "parameters": {
            name: {"required": False} | {k: p[k] for k in PARAM_KEYS if k in p}
            for name, p in m.get("parameters", {}).items()
        },
    }
    if "request" in m:
        result["request"] = _short(m["request"]["$ref"])
        result["request_schema"] = _expand(m["request"])
    if "response" in m:
        result["response"] = _short(m["response"]["$ref"])
    return result


@mcp.tool()
def describe_schema(name: str) -> dict:
    """Expand a nested schema referenced by describe_method."""
    ref = next((n for n in (name, SCHEMA_PREFIX + name) if n in SCHEMAS), None)
    if ref is None:
        return _error("INVALID_ARGUMENT", f"unknown schema {name!r}")
    return {"name": _short(ref), "schema": _expand({"$ref": ref})}


@mcp.tool()
def call(
    method: str,
    params: dict | None = None,
    body: dict | None = None,
    dry_run: bool = False,
    confirm: bool = False,
) -> dict:
    """Execute a GA4 Admin API method. Destructive methods need confirm=true; use dry_run to preview."""
    if method not in METHODS:
        return _error("INVALID_ARGUMENT", f"unknown method {method!r}; see list_methods")
    m = METHODS[method]
    spec = m.get("parameters", {})
    params = params or {}

    if unknown := [k for k in params if k not in spec]:
        return _error("INVALID_ARGUMENT", f"unknown params: {', '.join(unknown)}")
    if missing := [k for k, p in spec.items() if p.get("required") and k not in params]:
        return _error("INVALID_ARGUMENT", f"missing required params: {', '.join(missing)}")
    for k, v in params.items():
        pattern = spec[k].get("pattern")
        if spec[k]["location"] == "path" and pattern and not re.fullmatch(pattern, str(v)):
            return _error("INVALID_ARGUMENT", f"{k}={v!r} does not match {pattern}")
    if body is not None and "request" not in m:
        return _error("INVALID_ARGUMENT", f"{method} takes no request body")
    if body is None and "request" in m:
        body = {}

    http = m["httpMethod"]
    if ALLOWED and http != "GET" and method not in UNFILTERED:
        ids = set(re.findall(r"properties/(\d+)", json.dumps([params, body])))
        if not ids or not ids <= ALLOWED:
            targets = ", ".join(sorted(ids - ALLOWED)) or "none targeted"
            return _error("PERMISSION_DENIED", f"property not in GA4_ADMIN_ALLOWED_PROPERTIES: {targets}")

    if _destructive(method) and not dry_run and not confirm:
        return _error(
            "FAILED_PRECONDITION", f"{method} is destructive; re-call with confirm=true after the user approves"
        )

    def substitute(match: re.Match) -> str:
        reserved, name = match.groups()
        value = str(params[name])
        return value if reserved else quote(value, safe="")

    path = re.sub(r"\{(\+?)(\w+)\}", substitute, m["path"])
    query = {
        k: str(v).lower() if isinstance(v, bool) else v
        for k, v in params.items()
        if spec[k]["location"] != "path"
    }
    url = requests.Request(http, doc["rootUrl"] + path, params=query).prepare().url

    if dry_run:
        return {"ok": True, "dry_run": True, "http": http, "url": url, "body": body}

    try:
        r = session.request(http, url, json=body, timeout=60)
    except requests.RequestException as exc:
        return _error("UNAVAILABLE", str(exc))
    if r.status_code // 100 == 2:
        return {"ok": True, "status": r.status_code, "response": r.json() if r.content else {}}
    try:
        err = r.json()["error"]
    except (ValueError, KeyError, TypeError):
        return {"ok": False, "error": {"code": r.status_code, "status": f"HTTP_{r.status_code}", "message": r.text[:500]}}
    return {
        "ok": False,
        "error": {
            "code": err.get("code", r.status_code),
            "status": err.get("status", f"HTTP_{r.status_code}"),
            "message": err.get("message", ""),
            "details": err.get("details", []),
        },
    }


def main() -> None:
    mcp.run()

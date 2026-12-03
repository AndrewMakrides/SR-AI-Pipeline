"""An opt-in extraction route: the researcher's own Responses API host, model and key variable.

    [provider]
    endpoint = "https://api.example.com/v1"   # a base URL, or the full .../v1/responses URL
    model = "example-model-id"                # the id the host returns in each response
    key_env = "EXAMPLE_API_KEY"               # the environment variable holding the key

Without a config file nothing changes: new batches use the historical Qwen profile on the
Vercel AI Gateway. With one, the extraction calls and the inclusion (eligibility) call of a
batch go to that endpoint with the key read from ``key_env``; Jev passage routing stays on
the Vercel ``/v1/evaluate`` endpoint with ``AI_GATEWAY_API_KEY``.

The route is public settings only. The file never holds a key, a URL never carries
credentials or query parameters, and the batch protocol freezes the validated route so every
run, resume and retry of that batch uses it; there is no fallback to the default host.
Requests to a route carry no Vercel host pin and no temperature, and no rates are assumed:
its calls are reported as unpriced unless the host itself reports a cost (the Vercel gateway).
"""
from dataclasses import replace
import ipaddress
import os
from pathlib import Path
import re
import tomllib
from urllib.parse import urlsplit, urlunsplit

from pipeline.production_profile import ELIGIBILITY_MAX_OUTPUT_TOKENS, QWEN_BACKUP
from pipeline.runtime_policy import CredentialError

VERSION = "extraction-route-v1"
PROVIDER = "custom"
GATEWAY_HOST = "ai-gateway.vercel.sh"
# A historical key goes only to the host it was issued for, never to a researcher's endpoint.
RESERVED_KEYS = {"AI_GATEWAY_API_KEY": GATEWAY_HOST, "NEBIUS_API_KEY": "api.tokenfactory.nebius.com",
                 "OPENAI_API_KEY": "api.openai.com"}
SETTINGS = ("endpoint", "model", "key_env")
ROUTE_KEYS = {"version", "endpoint", "responses_url", "model", "key_env", "gateway_reported_cost"}
_KEY_ENV = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_UNSAFE = re.compile(r"[\s\x00-\x1f\x7f]")


class ExtractionRouteError(ValueError):
    """The extraction config file is missing, malformed or unsafe. Messages never echo values."""


def _loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _endpoint(value):
    """``(base_url, responses_url, host)`` of an endpoint, or an error naming what is wrong."""
    if not isinstance(value, str) or not value.strip() or _UNSAFE.search(value):
        raise ExtractionRouteError("endpoint must be a URL without spaces")
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise ExtractionRouteError("endpoint is not a valid URL") from None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ExtractionRouteError("endpoint must not contain credentials; name the key with key_env")
    if parts.query or parts.fragment or "?" in value or "#" in value:
        raise ExtractionRouteError("endpoint must not contain a query or fragment; name the key with key_env")
    if not host:
        raise ExtractionRouteError("endpoint needs a host name")
    if parts.scheme == "http":
        if not _loopback(host):
            raise ExtractionRouteError("endpoint must use https (plain http is accepted only for localhost)")
    elif parts.scheme != "https":
        raise ExtractionRouteError("endpoint must use https (plain http is accepted only for localhost)")
    path = parts.path.rstrip("/")
    if path.endswith("/responses") or path == "/responses":
        path = path[:-len("/responses")]
    netloc = (f"[{host}]" if ":" in host else host) + (f":{port}" if port is not None else "")
    base = urlunsplit((parts.scheme, netloc.lower(), path, "", ""))
    return base, base + "/responses", host.lower()


def build_route(settings):
    """The validated public route from the ``[provider]`` table's three settings."""
    if not isinstance(settings, dict):
        raise ExtractionRouteError("[provider] must be a table")
    unknown = sorted(set(settings) - set(SETTINGS))
    if unknown:
        raise ExtractionRouteError("Unknown setting(s) in [provider]: " + ", ".join(unknown)
                                   + "; the file takes endpoint, model and key_env only (never a key itself)")
    missing = [name for name in SETTINGS if name not in settings]
    if missing:
        raise ExtractionRouteError("[provider] is missing: " + ", ".join(missing))
    base, responses_url, host = _endpoint(settings["endpoint"])
    model = settings["model"]
    if not isinstance(model, str) or not model.strip() or len(model) > 200 or _UNSAFE.search(model):
        raise ExtractionRouteError("model must be a non-empty model id without spaces")
    key_env = settings["key_env"]
    if not isinstance(key_env, str) or not _KEY_ENV.fullmatch(key_env):
        raise ExtractionRouteError("key_env must be an environment variable name (letters, digits, underscore)")
    allowed = RESERVED_KEYS.get(key_env)
    if allowed is not None and host != allowed:
        raise ExtractionRouteError(f"key_env {key_env} belongs to {allowed}; choose a separate variable for this endpoint")
    return {"version": VERSION, "endpoint": base, "responses_url": responses_url, "model": model,
            "key_env": key_env, "gateway_reported_cost": host == GATEWAY_HOST}


def parse(text):
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise ExtractionRouteError("Extraction config is not valid TOML") from None
    if set(data) != {"provider"}:
        raise ExtractionRouteError("Extraction config must hold exactly one [provider] table")
    return build_route(data["provider"])


def load(path):
    """Read and validate an extraction config file (TOML)."""
    path = Path(os.path.expanduser(str(path)))
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise ExtractionRouteError(f"Cannot read extraction config {path}") from None
    return parse(text)


def validate(route):
    """A frozen route, checked again exactly as it was built; anything else is an error."""
    if not isinstance(route, dict) or set(route) != ROUTE_KEYS or route.get("version") != VERSION:
        raise ExtractionRouteError("Unknown or incomplete extraction route")
    if build_route({k: route[k] for k in SETTINGS}) != route:
        raise ExtractionRouteError("Extraction route is inconsistent")
    return route


def extraction_settings(route):
    """The batch extraction settings on this route: the default profile's budgets and reasoning,
    the route's model, no Vercel host pin and no temperature (not every Responses host takes one)."""
    validate(route)
    return replace(QWEN_BACKUP.extraction_settings(), model=route["model"], host=None, temperature=None)


def eligibility_settings(route):
    return replace(extraction_settings(route), reasoning_effort=QWEN_BACKUP.eligibility_reasoning,
                   max_output_tokens=ELIGIBILITY_MAX_OUTPUT_TOKENS)


def runtime_profile(route):
    """The batch profile entries this route sets (``prepare_batch``'s ``profile``)."""
    settings = extraction_settings(route)
    return {"provider": PROVIDER, "model": settings.model, "host": None, "reasoning": settings.reasoning_effort,
            "temperature": None, "route": dict(route)}


def pricing(route):
    """No rates are known for a researcher's route: every call is unpriced unless the host reports its
    own charge in the response (the Vercel gateway does). Historical Qwen rates never apply."""
    validate(route)
    return {"version": "unpriced-extraction-route-v1", "currency": "USD", "verified_on": None, "sources": [],
            "models": {}, "gateway_reported_cost": route["gateway_reported_cost"],
            "note": "Custom extraction route: no rates configured; calls without a host-reported charge are unpriced."}


def connection(route):
    validate(route)
    return {"base_url": route["endpoint"], "api_key_env": route["key_env"]}


def api_key(route):
    """The key named by ``key_env``, read from this process's environment only at execution."""
    validate(route)
    key = os.environ.get(route["key_env"])
    if not isinstance(key, str) or not key.strip() or _UNSAFE.search(key):
        raise CredentialError(f"The extraction route needs {route['key_env']} in the environment; no calls made")
    return key


def client(route):
    """A Responses client for this route: its base URL, its own key and no SDK retries.

    The client sends only what the route names. The OpenAI SDK reads ``OPENAI_ORG_ID``,
    ``OPENAI_PROJECT_ID`` and ``OPENAI_CUSTOM_HEADERS`` from the environment when it is built; any of
    them could carry another service's ``Authorization`` or identity to the researcher's host. They are
    dropped on this client instance only: the environment is never changed, so concurrent clients and
    the default Qwen path keep their behaviour. The route's own key still authorises every request.
    """
    from openai import OpenAI
    key = api_key(route)
    made = OpenAI(max_retries=0, base_url=route["endpoint"], api_key=key, organization="", project="",
                  default_headers={})
    made.organization = made.project = None
    # The SDK keeps the parsed OPENAI_CUSTOM_HEADERS on the instance (``_custom_headers``, with any
    # ambient Authorization remembered in ``_ambient_authorizations``). Refuse to run rather than send
    # inherited headers if a later SDK stores them elsewhere; tests pin this against the real SDK.
    if not isinstance(getattr(made, "_custom_headers", None), dict):
        raise RuntimeError("This OpenAI SDK version keeps custom headers differently; the extraction route "
                           "cannot guarantee it ignores OPENAI_CUSTOM_HEADERS")
    made._custom_headers = {}
    if hasattr(made, "_ambient_authorizations"):
        made._ambient_authorizations = frozenset()
    return made


def describe(route):
    validate(route)
    return f"{route['model']} at {route['responses_url']} (key from {route['key_env']})"

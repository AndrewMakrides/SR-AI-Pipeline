"""Separate PDF and extraction settings; offline modes need no credentials."""
from dataclasses import dataclass, asdict
from pathlib import Path
import math

PROJECT_ROOT = Path(__file__).resolve().parent
PARSE_FORMAT_VERSION = "1"
EXPORT_VERSION = "8"


# Account billing prices supplement the verbose catalog, which omits the
# cached-input rate. The account lists these products under eu-north1.
NEBIUS_API_PRICING = {
    "version": "nebius-account-and-catalog-2026-11-04",
    "currency": "USD",
    "verified_on": "2026-11-04",
    "sources": ["https://api.tokenfactory.nebius.com/v1/models?verbose=true",
                "https://tokenfactory.nebius.com/organization/prices"],
    "models": {
        "deepseek-ai/DeepSeek-V4.1-Flash": {
            "billing_mode": "cache_read",
            "input": "0.30",
            "cached_input": "0.01",
            "output": "1.20",
            "note": "Account billing prices: eu-north1; cached-input rate effective 2026-10-20. Estimate, not invoice.",
        },
        "deepseek-ai/DeepSeek-V4.1-Flash-1017": {
            "billing_mode": "cache_read",
            "input": "0.30",
            "cached_input": "0.006",
            "output": "1.20",
            "note": "Successor snapshot; catalog rates read from the Nebius models endpoint on 2026-11-04. Estimate, not invoice.",
        },
    },
}

# The gateway serves the same open-weights model through many hosts; a run records which host answered
# each call (``served_by``) because the gateway does not publish how each host serves it.
GATEWAY_API_PRICING = {
    "version": "vercel-gateway-catalog-2026-11-04b",
    "currency": "USD",
    "verified_on": "2026-11-04",
    "sources": ["https://ai-gateway.vercel.sh/v1/models",
                "https://ai-gateway.vercel.sh/v1/models/alibaba/qwen3.8-flash/endpoints"],
    "models": {
        "alibaba/qwen3.8-flash": {
            "billing_mode": "cache_read",
            "input": "0.15",
            "cached_input": "0.016",
            "output": "0.47",
            "note": "Alibaba host, no explicit cache writes. The Gateway-reported charge takes precedence.",
        },
        "deepseek/deepseek-v4.1-flash": {
            "billing_mode": "cache_read",
            "input": "0.30",
            "cached_input": "0.007",
            "output": "1.20",
            "note": "Gateway catalog rate on 2026-11-04 (varies by host). Estimate, not invoice.",
        },
    },
}

EXTRACTION_PROVIDERS = {
    "openai": {"base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY"},
    "gateway": {"base_url": "https://ai-gateway.vercel.sh/v1", "api_key_env": "AI_GATEWAY_API_KEY"},
    "nebius": {"base_url": "https://api.tokenfactory.nebius.com/v1/", "api_key_env": "NEBIUS_API_KEY"},
}


@dataclass(frozen=True)
class Settings:
    ocr_language: str = "latin"
    force_full_page_ocr: bool = False
    table_mode: str = "accurate"
    do_cell_matching: bool = True
    device: str = "cpu"
    num_threads: int = 4
    image_scale: float = 1.7

    def parse_settings(self):
        # Source rendering belongs to review exports, not parsing identity.
        return {k: v for k, v in asdict(self).items() if k != "image_scale"}


@dataclass(frozen=True)
class ExtractionSettings:
    model: str = "deepseek-ai/DeepSeek-V4.1-Flash"
    reasoning_effort: str | None = "medium"
    temperature: float | None = 0.0
    timeout_s: float = 120.0
    max_retries: int = 2
    max_output_tokens: int = 16000
    retry_initial_delay_s: float = 20.0
    retry_max_delay_s: float = 60.0
    # Fresh attempts after a response stops at max_output_tokens (reasoning runaway).
    incomplete_retries: int = 1
    # Gateway only: pin the upstream host (providerOptions.gateway.only); None lets the gateway choose.
    host: str | None = None

    def validate(self):
        if not self.model.strip():
            raise ValueError("Extraction model must not be empty")
        if type(self.max_retries) is not int or not 0 <= self.max_retries <= 5:
            raise ValueError("Extraction max_retries must be an integer from 0 to 5")
        if type(self.max_output_tokens) is not int or self.max_output_tokens <= 0:
            raise ValueError("Extraction max_output_tokens must be a positive integer")
        if type(self.incomplete_retries) is not int or not 0 <= self.incomplete_retries <= 2:
            raise ValueError("Extraction incomplete_retries must be an integer from 0 to 2")
        for name in ("timeout_s", "retry_initial_delay_s", "retry_max_delay_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Extraction {name} must be finite and positive")
        if self.retry_initial_delay_s > self.retry_max_delay_s:
            raise ValueError("Initial retry delay exceeds maximum retry delay")
        if self.temperature is not None and (isinstance(self.temperature, bool)
                or not isinstance(self.temperature, (int, float)) or not 0 <= self.temperature <= 2):
            raise ValueError("Temperature must be between 0 and 2, or None to omit it")
        if self.reasoning_effort not in {None, "none", "minimal", "low", "medium", "high", "xhigh", "max"}:
            raise ValueError("Unknown reasoning effort")
        if self.host is not None and (not isinstance(self.host, str) or not self.host.strip()):
            raise ValueError("host must be a non-empty host slug or None")



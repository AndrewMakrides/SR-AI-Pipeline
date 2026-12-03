"""Explicit project-local credentials for the normal batch runner.

Loads only at hosted execution, never during preparation or offline reporting.
The process environment is restored when the batch finishes or raises.
"""
from contextlib import contextmanager
import os
from pathlib import Path

from pipeline.runtime_policy import CredentialError


@contextmanager
def project_credential(root):
    # Disable dotenv interpolation so an inherited variable can never become the
    # selected credential through ${NEBIUS_API_KEY} or another inherited name.
    from dotenv import dotenv_values
    try:
        key = dotenv_values(Path(root) / ".env.nebius.local", interpolate=False).get("NEBIUS_API_KEY")
    except Exception:
        raise CredentialError("Unable to read the explicit project-local Nebius credential; no calls made") from None
    if not isinstance(key, str) or not key.strip() or "${" in key or "\n" in key or "\r" in key:
        raise CredentialError("Explicit project-local Nebius credential is missing or invalid; no calls made")
    old = os.environ.get("NEBIUS_API_KEY")
    os.environ["NEBIUS_API_KEY"] = key
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("NEBIUS_API_KEY", None)
        else:
            os.environ["NEBIUS_API_KEY"] = old

# Existing batch monkeypatch/API seam, without importing a historical runner.
_project_credential = project_credential

"""FastAPI app entrypoint."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager


_TLS_BUNDLE_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")


def _apply_extra_ca_bundle() -> None:
    """Honor an optional corporate / custom CA bundle for outbound TLS.

    Why: networks doing TLS inspection (Cisco Secure Access / Umbrella,
    Zscaler, Netskope, corporate Squid, etc.) present a chain re-signed
    by a private root. ``requests`` (used by ``huggingface_hub``) and
    ``httpx`` always trust ``certifi.where()`` — which by design never
    contains private roots — so model downloads fail with
    ``CERTIFICATE_VERIFY_FAILED``. The fix is to point all HTTP clients
    at a bundle that *does* contain the corporate root.

    Behavior:
      * If the user already set ``SSL_CERT_FILE``, ``REQUESTS_CA_BUNDLE``,
        or ``CURL_CA_BUNDLE``, we never override them.
      * If ``EXTRA_CA_BUNDLE`` is set, we propagate it to all three so
        urllib, requests, and httpx agree on the same trust store.
      * Otherwise we do nothing: stock Python defaults (system store for
        urllib, certifi for requests/httpx) work for the common case.

    We never silently disable verification.

    Must run BEFORE any HTTP client (huggingface_hub, httpx, requests)
    is imported so the values are picked up at SSLContext construction.
    """
    bundle = os.environ.get("EXTRA_CA_BUNDLE", "").strip()
    if not bundle:
        return
    # Reject obviously bad paths so we don't half-configure the process.
    if not os.path.isfile(bundle):
        logging.getLogger(__name__).warning(
            "EXTRA_CA_BUNDLE=%r does not exist; ignoring.", bundle
        )
        return
    for var in _TLS_BUNDLE_VARS:
        os.environ.setdefault(var, bundle)


_apply_extra_ca_bundle()

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from app import __version__  # noqa: E402
from app.api import jobs as jobs_api  # noqa: E402
from app.api import schema as schema_api  # noqa: E402
from app.core.config import ensure_dirs, settings  # noqa: E402
from app.core.worker import queue_lifespan  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    async with queue_lifespan():
        yield


app = FastAPI(
    title="ytshorts-gen",
    version=__version__,
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

# CORS locked to the configured dev origin only. No "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
    max_age=600,
)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": __version__}


app.include_router(jobs_api.router, prefix="/api", tags=["jobs"])
app.include_router(schema_api.router, prefix="/api", tags=["schema"])

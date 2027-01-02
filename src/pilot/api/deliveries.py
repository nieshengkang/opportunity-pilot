"""E09 HTTP boundary: generate the formal package and stream authorized downloads.

The routes only authenticate, parse the body/headers and wrap the application
use cases in a transaction; every rule (R6 real-time authorization, lazy
expiry, digests, audits) lives in ``pilot.application.delivery`` so the /web
pages (T14-FE W11–W13) reuse the same logic.
"""

from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import Response as HTTPResponse
from pydantic import BaseModel

from pilot.adapters.artifact_store import ArtifactStore
from pilot.api.opportunities import Key, Principal, transaction
from pilot.application.delivery import DeliveryRequest, generate_package, read_download
from pilot.config import Settings

router = APIRouter(prefix="/v1", tags=["交付"])


class ArtifactOut(BaseModel):
    id: str
    kind: str
    format: str
    filename: str
    size_bytes: int
    digest: str
    content_type: str
    download_url: str


class PackageManifestOut(BaseModel):
    package_id: str
    status: str
    quote_id: str
    revision: int
    content_hash: str
    template_version: str
    price_version: str
    release_id: str
    approval_policy_version: str
    generated_at: str
    manifest: dict[str, Any]
    artifacts: list[ArtifactOut]


def _artifact_store(request: Request) -> ArtifactStore:
    settings: Settings = request.app.state.settings
    return ArtifactStore(settings.artifact_dir)


@router.post(
    "/quotes/{quote_id}/artifacts",
    status_code=201,
    response_model=PackageManifestOut,
    responses={200: {"model": PackageManifestOut}},
)
def create_artifacts(
    request: Request,
    response: Response,
    identity: Principal,
    quote_id: str,
    body: DeliveryRequest,
    key: Key,
) -> PackageManifestOut:
    with transaction(request, identity) as (conn, actor):
        result = generate_package(
            conn,
            actor,
            quote_id,
            payload=body,
            idempotency_key=key,
            trace_id=request.state.trace_id,
            artifact_store=_artifact_store(request),
        )
        validated = PackageManifestOut.model_validate(result.body)
        response.status_code = result.status_code
        return validated


@router.get("/artifacts/{artifact_id}/download", response_class=HTTPResponse)
def download_artifact(
    request: Request,
    identity: Principal,
    artifact_id: str,
) -> Response:
    with transaction(request, identity) as (conn, actor):
        download = read_download(
            conn,
            actor,
            artifact_id,
            trace_id=request.state.trace_id,
            artifact_store=_artifact_store(request),
        )
    # The 200 stream leaves the transaction boundary after a successful commit:
    # audits are durable before the first byte is sent.
    headers = {
        "Content-Disposition": f'attachment; filename="{download.body["filename"]}"',
        "X-Content-SHA256": download.body["digest"],
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(
        content=download.data,
        status_code=200,
        media_type=download.body["content_type"],
        headers=headers,
    )

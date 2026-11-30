"""Upload audio chunks with size checks, profile ownership, and retry safety."""

import base64
import binascii
import json
from typing import Any

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from server.api.deps import CurrentProfile, DbDep
from server.core.config import settings
from server.core.exceptions import BadRequestError, ConflictError, PayloadTooLargeError
from server.models import AudioChunk, Profile
from server.services import session as session_service

router = APIRouter(tags=["chunks"])


def _declared_length(request: Request) -> int | None:
    raw = request.headers.get("content-length")
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


async def _payload_from_request(request: Request, *, max_bytes: int) -> tuple[bytes, int | None]:
    declared = _declared_length(request)
    if declared is not None and declared > max_bytes:
        raise PayloadTooLargeError(f"A chunk may contain at most {max_bytes} bytes")

    content_type = request.headers.get("content-type", "application/octet-stream").lower()
    seq: int | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        seq_value = form.get("seq")
        if seq_value is not None:
            try:
                seq = int(str(seq_value))
            except ValueError:
                raise BadRequestError("The seq field must be a non-negative integer") from None
        upload: Any = next(
            (form.get(name) for name in ("file", "audio", "chunk", "data")
             if form.get(name) is not None),
            None,
        )
        if isinstance(upload, StarletteUploadFile):
            data = await upload.read(max_bytes + 1)
        elif isinstance(upload, str):
            data = upload.encode("utf-8")
        else:
            raise BadRequestError("Multipart upload must include a file, audio, chunk, or data field")
    elif "application/json" in content_type:
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise BadRequestError("Invalid JSON request body") from None
        if not isinstance(body, dict):
            raise BadRequestError("JSON upload must be an object containing seq and base64 data")
        if body.get("seq") is not None:
            try:
                seq = int(body["seq"])
            except (TypeError, ValueError):
                raise BadRequestError("The seq field must be a non-negative integer") from None
        raw_data = body.get("data", body.get("audio_base64", body.get("chunk")))
        if not isinstance(raw_data, str):
            raise BadRequestError("JSON upload must include base64-encoded data")
        try:
            data = base64.b64decode(raw_data, validate=True)
        except (binascii.Error, ValueError):
            raise BadRequestError("The data field must be valid base64") from None
    else:
        # Raw application/octet-stream and audio/* bodies are preferred for binary chunks.
        buffer = bytearray()
        async for part in request.stream():
            buffer.extend(part)
            if len(buffer) > max_bytes:
                raise PayloadTooLargeError(f"A chunk may contain at most {max_bytes} bytes")
        data = bytes(buffer)

    if len(data) > max_bytes:
        raise PayloadTooLargeError(f"A chunk may contain at most {max_bytes} bytes")
    if not data:
        raise BadRequestError("The uploaded chunk is empty")
    return data, seq


def _store_chunk(db: Session, *, session_id: int, seq: int, data: bytes) -> None:
    if seq < 0:
        raise BadRequestError("seq must be a non-negative integer")

    existing = db.scalar(
        select(AudioChunk).where(AudioChunk.session_id == session_id, AudioChunk.seq == seq)
    )
    if existing is not None:
        if existing.data != data:
            raise ConflictError("A different chunk already exists at this sequence number")
        return  # exact retries are idempotent

    db.add(AudioChunk(session_id=session_id, seq=seq, data=data))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(AudioChunk).where(AudioChunk.session_id == session_id, AudioChunk.seq == seq)
        )
        if existing is None or existing.data != data:
            raise ConflictError("A different chunk already exists at this sequence number") from None


async def _upload(
    request: Request,
    session_id: int,
    seq: int | None,
    profile: Profile,
    db: Session,
) -> Response:
    session_service.get_owned_session(db, profile, session_id)
    data, body_seq = await _payload_from_request(request, max_bytes=settings.max_chunk_bytes)
    actual_seq = seq if seq is not None else body_seq
    if actual_seq is None:
        raise BadRequestError("Provide seq in the URL, query string, or JSON/multipart body")
    if body_seq is not None and seq is not None and body_seq != seq:
        raise BadRequestError("The sequence number in the body does not match the URL")
    _store_chunk(db, session_id=session_id, seq=actual_seq, data=data)
    return Response(status_code=204)


@router.post("/sessions/{session_id}/chunks/{seq}", status_code=204)
@router.put("/sessions/{session_id}/chunks/{seq}", status_code=204)
async def upload_chunk_by_path(
    request: Request,
    session_id: int,
    seq: int,
    profile: CurrentProfile,
    db: DbDep,
) -> Response:
    return await _upload(request, session_id, seq, profile, db)


@router.post("/sessions/{session_id}/chunks", status_code=204)
async def upload_chunk_by_query(
    request: Request,
    session_id: int,
    profile: CurrentProfile,
    db: DbDep,
    seq: int | None = Query(default=None, ge=0),
) -> Response:
    return await _upload(request, session_id, seq, profile, db)


# Compatibility alias for older clients that posted to /chunks/{session_id}/{seq}.
@router.post("/chunks/{session_id}/{seq}", status_code=204)
async def upload_chunk_legacy(
    request: Request,
    session_id: int,
    seq: int,
    profile: CurrentProfile,
    db: DbDep,
) -> Response:
    return await _upload(request, session_id, seq, profile, db)

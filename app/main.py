import json
import logging
from hmac import compare_digest
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Path, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.exceptions import GoogleAuthError
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
from pydantic import BaseModel, ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import youtube
from .config import settings
from .schemas import (
    AnalyticsSummary, CommentReply, Health, Identifier, MetadataUpdate,
    PlaylistCreate, PlaylistItem, PlaylistPosition, Resource, ResourcePage, UploadMetadata,
)

logger = logging.getLogger(__name__)
app = FastAPI(title="Muse YouTube Bridge", version="1.0.0")


class ErrorResponse(BaseModel):
    error: str


def error_response(status: int, message: str, headers=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message}, headers=headers)


@app.exception_handler(StarletteHTTPException)
def http_error(request: Request, exc: StarletteHTTPException):
    return error_response(exc.status_code, str(exc.detail), exc.headers)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
def validation_error(request: Request, exc: RequestValidationError | ValidationError):
    fields = sorted({".".join(map(str, issue["loc"])) for issue in exc.errors()})
    detail = ", ".join(field for field in fields if field)
    return error_response(400, f"Invalid request. Check: {detail}." if detail else "Invalid request fields.")


@app.exception_handler(HttpError)
def youtube_error(request: Request, exc: HttpError):
    return error_response(*youtube.classify_error(exc))


@app.exception_handler(GoogleAuthError)
def oauth_error(request: Request, exc: GoogleAuthError):
    logger.warning("Google OAuth failed (%s)", type(exc).__name__)
    return error_response(500, "Google OAuth failed. Check server credentials or reauthorize the channel.")


@app.middleware("http")
async def handle_unexpected_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        logger.error("Bridge request failed (%s)", type(exc).__name__)
        return error_response(500, "The bridge could not complete the request.")


app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


bearer = HTTPBearer(auto_error=False)


def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    expected = settings.api_auth_token.get_secret_value()
    if not expected:
        raise HTTPException(503, "Bridge authentication is not configured.")
    if credentials is None or not compare_digest(credentials.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Provide a valid Bearer token.", {"WWW-Authenticate": "Bearer"})


@app.get("/health", response_model=Health, responses={503: {"model": Health}})
def health(response: Response):
    configured = settings.youtube_configured
    if not configured:
        response.status_code = 503
    return Health(status="ok" if configured else "degraded", youtubeConfigured=configured)


router = APIRouter(
    dependencies=[Depends(authorize)],
    responses={code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 429, 500, 503)},
)
YouTube = Annotated[object, Depends(youtube.client)]


@router.get("/channel/info", response_model=Resource)
def channel_info(api: YouTube):
    return youtube.channel(api)


@router.get("/channel/analytics-summary", response_model=AnalyticsSummary)
def analytics_summary(api: YouTube, limit: Annotated[int, Query(ge=1, le=50)] = 10):
    return youtube.summary(api, limit)


@router.post("/videos/metadata", response_model=Resource)
def update_video(data: MetadataUpdate, api: YouTube):
    return youtube.update_metadata(api, data)


@router.post("/videos/upload", status_code=201, response_model=Resource)
def upload_video(
    api: YouTube,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    description: Annotated[str, Form()] = "",
    tags: Annotated[str, Form(description="JSON array of strings")] = "[]",
    categoryId: Annotated[str, Form()] = "22",
    privacyStatus: Annotated[str, Form()] = "private",
):
    try:
        parsed_tags = json.loads(tags)
    except ValueError:
        raise HTTPException(400, "tags must be a JSON array of strings.") from None
    if not isinstance(parsed_tags, list):
        raise HTTPException(400, "tags must be a JSON array of strings.")
    data = UploadMetadata(
        title=title, description=description, tags=parsed_tags,
        categoryId=categoryId, privacyStatus=privacyStatus,
    )
    if not file.size:
        raise HTTPException(400, "Upload a nonempty video file.")
    if file.size > settings.max_upload_bytes:
        raise HTTPException(413, "Video exceeds the server upload limit.")
    content_type = file.content_type or "application/octet-stream"
    if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
        raise HTTPException(400, "Use a video MIME type or application/octet-stream.")
    media = MediaIoBaseUpload(file.file, content_type, chunksize=8 * 1024 * 1024, resumable=True)
    snippet = data.model_dump(exclude={"privacyStatus"}, exclude_none=True)
    request = api.videos().insert(
        part="snippet,status", body={"snippet": snippet, "status": {"privacyStatus": data.privacyStatus}},
        media_body=media,
    )
    result = None
    while result is None:
        _, result = request.next_chunk()
    return result


@router.get("/comments", response_model=ResourcePage)
def list_comments(
    api: YouTube,
    videoId: Annotated[Identifier | None, Query()] = None,
    channelId: Annotated[Identifier | None, Query()] = None,
    pageSize: Annotated[int, Query(ge=1, le=100)] = 20,
    pageToken: Annotated[str | None, Query()] = None,
):
    if videoId and channelId:
        raise HTTPException(400, "Use either videoId or channelId.")
    target = {"videoId": videoId} if videoId else {
        "allThreadsRelatedToChannelId": channelId or youtube.channel(api)["id"],
    }
    return api.commentThreads().list(
        part="snippet,replies", textFormat="plainText", order="time",
        maxResults=pageSize, pageToken=pageToken, **target,
    ).execute()


@router.post("/comments/reply", status_code=201, response_model=Resource)
def reply(data: CommentReply, api: YouTube):
    return api.comments().insert(
        part="snippet", body={"snippet": {"parentId": data.parentId, "textOriginal": data.text}},
    ).execute()


@router.post("/playlists", status_code=201, response_model=Resource)
def create_playlist(data: PlaylistCreate, api: YouTube):
    return api.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {"title": data.title, "description": data.description},
            "status": {"privacyStatus": data.privacyStatus},
        },
    ).execute()


@router.get("/playlists/{playlistId}/videos", response_model=ResourcePage)
def list_playlist_videos(
    playlistId: Annotated[Identifier, Path()], api: YouTube,
    pageSize: Annotated[int, Query(ge=1, le=50)] = 20,
    pageToken: Annotated[str | None, Query()] = None,
):
    return api.playlistItems().list(
        part="snippet,contentDetails", playlistId=playlistId, maxResults=pageSize, pageToken=pageToken,
    ).execute()


@router.post("/playlists/{playlistId}/videos", status_code=201, response_model=Resource)
def add_playlist_video(playlistId: Annotated[Identifier, Path()], data: PlaylistItem, api: YouTube):
    snippet = {
        "playlistId": playlistId,
        "resourceId": {"kind": "youtube#video", "videoId": data.videoId},
    }
    if data.position is not None:
        snippet["position"] = data.position
    return api.playlistItems().insert(part="snippet", body={"snippet": snippet}).execute()


@router.patch("/playlist-items/{playlistItemId}", response_model=Resource)
def move_playlist_video(playlistItemId: Annotated[Identifier, Path()], data: PlaylistPosition, api: YouTube):
    items = api.playlistItems().list(part="snippet", id=playlistItemId).execute().get("items", [])
    if not items:
        raise HTTPException(404, "Playlist item not found.")
    current = items[0]["snippet"]
    return api.playlistItems().update(
        part="snippet",
        body={
            "id": playlistItemId,
            "snippet": {
                "playlistId": current["playlistId"],
                "resourceId": current["resourceId"],
                "position": data.position,
            },
        },
    ).execute()


@router.delete("/playlist-items/{playlistItemId}", status_code=204)
def remove_playlist_video(playlistItemId: Annotated[Identifier, Path()], api: YouTube):
    api.playlistItems().delete(id=playlistItemId).execute()
    return Response(status_code=204)


app.include_router(router)


def bridge_openapi():
    schema = original_openapi()
    for path in schema["paths"].values():
        for operation in path.values():
            operation.get("responses", {}).pop("422", None)
    schema.get("components", {}).get("schemas", {}).pop("HTTPValidationError", None)
    schema.get("components", {}).get("schemas", {}).pop("ValidationError", None)
    return schema


original_openapi = app.openapi
app.openapi = bridge_openapi

from fastapi.responses import PlainTextResponse

@app.get("/.well-known/muse-challenge/{token}", response_class=PlainTextResponse, include_in_schema=False)
async def muse_challenge(token: str):
    if token == "afe30248b910d4f71c0d36333337ca72f7bacbe244c3ce0c1cad5c20a0212ec1":
        return f"muse-challenge={token}"
    from fastapi import HTTPException
    raise HTTPException(status_code=404, detail="Not found")

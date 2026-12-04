import json
import logging
from collections.abc import Iterator

from fastapi import HTTPException
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import settings
from .oauth import youtube_credentials

logger = logging.getLogger(__name__)


def client() -> Iterator:
    if not settings.youtube_configured:
        raise HTTPException(500, "Configure YouTube OAuth credentials on the server.")
    with build("youtube", "v3", credentials=youtube_credentials(), cache_discovery=False) as api:
        yield api


def channel(api):
    channels = api.channels().list(
        part="snippet,statistics,contentDetails", mine=True, maxResults=1,
    ).execute().get("items", [])
    if not channels:
        raise HTTPException(404, "No channel was found for this OAuth account.")
    return channels[0]


def summary(api, limit: int):
    owner = channel(api)
    uploads = owner["contentDetails"]["relatedPlaylists"]["uploads"]
    items = api.playlistItems().list(
        part="contentDetails", playlistId=uploads, maxResults=limit,
    ).execute().get("items", [])
    ids = list(dict.fromkeys(item["contentDetails"]["videoId"] for item in items))
    videos = []
    if ids:
        resources = api.videos().list(part="snippet,statistics", id=",".join(ids)).execute()
        by_id = {video["id"]: video for video in resources.get("items", [])}
        videos = [by_id[video_id] for video_id in ids if video_id in by_id]
    stats = [video.get("statistics", {}) for video in videos]

    def total(field: str) -> int | None:
        if any(field not in row for row in stats):
            return None
        return sum(int(row[field]) for row in stats)

    views = total("viewCount")
    likes = total("likeCount")
    comments = total("commentCount")
    engagement = None
    if views and likes is not None and comments is not None:
        engagement = round(100 * (likes + comments) / views, 2)
    return {
        "channelId": owner["id"],
        "channelStatistics": owner["statistics"],
        "sampleSize": len(videos),
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagementRatePercent": engagement,
        "videos": videos,
    }


def update_metadata(api, data):
    changes = data.model_dump(exclude={"videoId", "privacyStatus"}, exclude_none=True)
    parts = []
    if changes:
        parts.append("snippet")
    if data.privacyStatus is not None:
        parts.append("status")
    requested_parts = ",".join(parts)
    videos = api.videos().list(part=requested_parts, id=data.videoId).execute().get("items", [])
    if not videos:
        raise HTTPException(404, "Video not found.")
    current = videos[0]
    body = {"id": data.videoId}
    if changes:
        writable = ("title", "categoryId", "description", "tags", "defaultLanguage", "defaultAudioLanguage")
        body["snippet"] = {key: current["snippet"][key] for key in writable if key in current["snippet"]}
        body["snippet"].update(changes)
    if data.privacyStatus is not None:
        writable = ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
        body["status"] = {key: current["status"][key] for key in writable if key in current["status"]}
        if data.privacyStatus == "private" and "publishAt" in current["status"]:
            body["status"]["publishAt"] = current["status"]["publishAt"]
        body["status"]["privacyStatus"] = data.privacyStatus
    return api.videos().update(part=requested_parts, body=body).execute()


def classify_error(exc: HttpError) -> tuple[int, str]:
    status = exc.resp.status
    try:
        errors = json.loads(exc.content).get("error", {}).get("errors", [])
        reasons = {error.get("reason") for error in errors}
    except (ValueError, TypeError, AttributeError):
        reasons = set()

    logger.warning("YouTube rejected request (status=%s)", status)
    if status == 429 or reasons & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded", "uploadLimitExceeded"}:
        return 429, "YouTube quota or rate limit reached. Check Google Cloud quotas and retry when available."
    if status == 404:
        return 404, "The requested YouTube resource was not found."
    if status in {400, 409, 412}:
        return 400, "YouTube rejected the request. Check the IDs, field values and resource state."
    if status == 403:
        if "commentsDisabled" in reasons:
            return 403, "Comments are disabled for this video."
        return 403, "YouTube denied this action. Check channel ownership, permissions and OAuth scopes."
    if status == 401:
        return 500, "YouTube rejected the server credentials. Reauthorize the channel."
    return 500, "YouTube could not complete the request. Try again later."

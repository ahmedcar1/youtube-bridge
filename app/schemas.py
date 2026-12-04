from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+$", max_length=200)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^<>]+$")]
Description = Annotated[str, StringConstraints(max_length=5000, pattern=r"^[^<>]*$")]
Privacy = Literal["private", "unlisted", "public"]
Resource = dict[str, Any]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    youtubeConfigured: bool


class ResourcePage(BaseModel):
    items: list[Resource]
    nextPageToken: str | None = None


class AnalyticsSummary(BaseModel):
    channelId: str
    channelStatistics: Resource
    sampleSize: int
    views: int | None
    likes: int | None
    comments: int | None
    engagementRatePercent: float | None
    videos: list[Resource]


class VideoFields(Input):
    title: Title | None = None
    description: Description | None = None
    tags: list[str] | None = None
    privacyStatus: Privacy | None = None

    @field_validator("tags")
    @classmethod
    def check_tags(cls, tags: list[str] | None) -> list[str] | None:
        if tags and (
            any(not tag.strip() or len(tag) > 100 for tag in tags)
            or sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + len(tags) - 1 > 500
        ):
            raise ValueError("Tags must be nonempty and fit YouTube's 500-character limit.")
        return tags


class MetadataUpdate(VideoFields):
    videoId: Identifier

    @model_validator(mode="after")
    def require_change(self):
        if all(value is None for value in self.model_dump(exclude={"videoId"}).values()):
            raise ValueError("Provide title, description, tags or privacyStatus.")
        return self


class UploadMetadata(VideoFields):
    title: Title
    description: Description = ""
    privacyStatus: Privacy = "private"
    categoryId: Annotated[str, StringConstraints(pattern=r"^[0-9]{1,5}$")] = "22"


class CommentReply(Input):
    parentId: Identifier
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


class PlaylistCreate(Input):
    title: Title
    description: Annotated[str, StringConstraints(max_length=5000)] = ""
    privacyStatus: Privacy = "private"


class PlaylistItem(Input):
    videoId: Identifier
    position: int | None = Field(default=None, ge=0)


class PlaylistPosition(Input):
    position: int = Field(ge=0)

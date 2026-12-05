from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Genre = Literal["storyteller", "explainer", "comic"]
ProjectMode = Literal["single_narrator", "multi_voice"]
Framing = Literal["fit", "fill"]
PageOrientation = Literal["portrait", "landscape"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=120)
    genre: Genre
    mode: ProjectMode | None = None

    @field_validator("title")
    @classmethod
    def title_must_have_visible_characters(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Project title cannot be empty")
        return value


class ProjectSettingsUpdate(BaseModel):
    narrator_voice_id: str | None = Field(default=None, max_length=40)
    narrator_speed: float | None = Field(default=None, ge=0.5, le=2.0)
    burn_subtitles: bool | None = None
    video_zoom: float | None = Field(default=None, ge=0, le=0.15)
    framing: Framing | None = None
    subtitle_size: int | None = Field(default=None, ge=20, le=80)
    images_per_group: int | None = Field(default=None, ge=1, le=4)
    page_orient: PageOrientation | None = None


class ProjectSummary(BaseModel):
    id: str
    title: str
    genre: Genre
    mode: ProjectMode
    project_path: str
    created_at: datetime
    updated_at: datetime
    has_thumbnail: bool = False
    thumbnail_version: str | None = None


class ProjectDetail(ProjectSummary):
    settings: dict[str, object]
    character_count: int = 0
    beat_count: int = 0
    restored_with_new_id: bool = False


class CharacterCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=4000)
    key_traits: str = Field(default="", max_length=1000)
    voice_id: str | None = Field(default=None, max_length=40)
    voice_speed: float = Field(default=1.0, ge=0.5, le=2.0)


class CharacterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=4000)
    key_traits: str | None = Field(default=None, max_length=1000)
    voice_id: str | None = Field(default=None, max_length=40)
    voice_speed: float | None = Field(default=None, ge=0.5, le=2.0)


class CharacterOut(BaseModel):
    id: str
    name: str
    description: str
    key_traits: str
    voice_id: str | None = None
    voice_speed: float = 1.0
    reference_image: str | None = None
    created_at: str
    updated_at: str


class BeatCreate(BaseModel):
    text: str = Field(default="", max_length=10000)
    scene_description: str = Field(default="", max_length=10000)
    character_ids: list[str] = Field(default_factory=list)
    primary_character_id: str | None = None
    kind: Literal["beat", "intro", "outro"] = "beat"
    hold_sec: float = Field(default=4.0, ge=0.5, le=60)
    extra_scene_descriptions: list[str] = Field(default_factory=list)


class BeatUpdate(BaseModel):
    text: str | None = Field(default=None, max_length=10000)
    scene_description: str | None = Field(default=None, max_length=10000)
    character_ids: list[str] | None = None
    primary_character_id: str | None = None
    kind: Literal["beat", "intro", "outro"] | None = None
    hold_sec: float | None = Field(default=None, ge=0.5, le=60)
    extra_scene_descriptions: list[str] | None = None
    share_previous_image: bool | None = None


class BeatOut(BaseModel):
    id: str
    text: str
    scene_description: str
    character_ids: list[str]
    primary_character_id: str | None = None
    kind: Literal["beat", "intro", "outro"] = "beat"
    hold_sec: float = 4.0
    extra_scene_descriptions: list[str] = Field(default_factory=list)
    image_unit_id: str | None = None
    hold_image: bool = False
    duration_sec: float | None = None
    audio_status: str = "pending"
    image_status: str = "pending"
    sort_order: int = 0


class BeatSheetIngest(BaseModel):
    raw_json: str = Field(min_length=2, max_length=5_000_000)


class GroupingUpdate(BaseModel):
    per_image: int = Field(default=1, ge=1, le=4)
    orient: PageOrientation = "portrait"


class BeatOrderUpdate(BaseModel):
    beat_ids: list[str] = Field(min_length=0, max_length=10000)


class SavedStylePayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    style: str = Field(min_length=1, max_length=4000)


class ImageStyleUpdate(BaseModel):
    style: str = Field(min_length=1, max_length=4000)


class ImageVersionSelect(BaseModel):
    version: int = Field(ge=1)


class VoiceAuditionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=500)
    voice_id: str = Field(pattern=r"^[ab][fm]_[a-z0-9_]+$", max_length=40)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


class GenerateRequest(BaseModel):
    force: bool = False
    beat_ids: list[str] | None = None

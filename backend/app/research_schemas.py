from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ResearchRunRequest(BaseModel):
    question: str = Field(min_length=8, max_length=500)
    source_item_ids: list[int] = Field(default_factory=list, max_length=5)
    include_own_x_posts: bool = False
    include_web_search: bool = False


class ResearchFinding(BaseModel):
    statement: str
    evidence_ids: list[str]
    limitation: str


class ResearchRecommendation(BaseModel):
    title: str
    rationale: str
    draft_brief: str
    evidence_ids: list[str]
    confidence: Literal["low", "moderate", "high"]


class ResearchRunData(BaseModel):
    id: int
    question: str
    summary: str
    findings: list[ResearchFinding]
    recommendations: list[ResearchRecommendation]
    evidence_catalog: list[dict]
    created_at: datetime
    expires_at: datetime

    model_config = {"from_attributes": True}


class WorkspaceMemoryUpdate(BaseModel):
    content: str = Field(max_length=5000)


class WorkspaceMemoryData(BaseModel):
    content: str
    updated_at: datetime | None = None


class ResearchFeedbackUpdate(BaseModel):
    rating: Literal["useful", "not_useful"]
    note: str = Field(default="", max_length=1000)


class ResearchFeedbackData(BaseModel):
    run_id: int
    rating: Literal["useful", "not_useful"]
    note: str
    created_at: datetime

    model_config = {"from_attributes": True}


class XResearchSyncData(BaseModel):
    account_name: str
    username: str
    posts_observed: int
    observed_at: datetime

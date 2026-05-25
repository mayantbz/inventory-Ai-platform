from typing import Any

from pydantic import BaseModel, Field


class DatasetOut(BaseModel):
    id: int
    name: str
    status: str


class UploadResponse(BaseModel):
    dataset_id: int
    status: str
    validation: dict[str, Any]


class AnalyzeResponse(BaseModel):
    dataset_id: int
    status: str
    result: dict[str, Any]


class ChatRequest(BaseModel):
    dataset_id: int
    session_id: str | None = None
    page_context: dict[str, Any] = Field(default_factory=dict)
    message: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str


class SimulationRequest(BaseModel):
    dataset_id: int
    shortage_material_code: str
    substitute_material_code: str
    substitute_qty: float


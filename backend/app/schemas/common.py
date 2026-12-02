"""Common shared Pydantic response models."""

from typing import Generic, TypeVar, Optional, Any
from pydantic import BaseModel, Field

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    success: bool = Field(default=True)
    message: str = Field(default="Operation completed successfully.")
    data: Optional[T] = None
    error: Optional[str] = None

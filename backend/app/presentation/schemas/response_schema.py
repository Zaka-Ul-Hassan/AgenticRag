"""Defines the generic API response envelope and its constructors.
Provides response schema functionality.
"""

from typing import Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ResponseSchema(BaseModel, Generic[T]):
    status: bool
    message: str
    data: Optional[T] = None

    @classmethod
    def success(cls, data=None, message: str = "OK") -> "ResponseSchema":
        """Create a successful response containing optional data."""
        return cls(status=True, message=message, data=data)

    @classmethod
    def error(cls, message: str, data=None) -> "ResponseSchema":
        """Create an error response containing a message and optional data."""
        return cls(status=False, message=message, data=data)


ApiResponse = ResponseSchema

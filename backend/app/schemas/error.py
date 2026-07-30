"""
Shared schema describing the JSON shape of every error response.

Not used to construct responses directly — the global exception handlers in
`app.core.exceptions` build plain dicts so that module has no dependency on
Pydantic response models. This schema exists purely so route definitions can
reference it via `responses={...}` and get an accurate OpenAPI/Swagger doc
for their error cases.
"""
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    success: bool = False
    request_id: str | None = None
    error: ErrorDetail

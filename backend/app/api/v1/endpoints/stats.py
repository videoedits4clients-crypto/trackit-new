"""
Stats endpoint.

A single summary aggregating counts across Customers, Licenses, Machines,
and the current latest AppVersion -- intended to power the future React
admin dashboard's landing view. All aggregation logic lives in
`StatsService`; this route just calls it and shapes the response.
"""
from fastapi import APIRouter, Depends

from app.api.deps import get_stats_service
from app.schemas.common import SuccessResponse
from app.schemas.stats import StatsResponse
from app.services.stats_service import StatsService

router = APIRouter()


@router.get(
    "",
    response_model=SuccessResponse[StatsResponse],
    summary="Dashboard summary stats",
    description="Aggregate counts: total customers, total licenses, active licenses, "
    "total machines, and the current latest app version.",
)
def get_stats(
    service: StatsService = Depends(get_stats_service),
) -> SuccessResponse[StatsResponse]:
    return SuccessResponse(data=StatsResponse(**service.get_stats()))

from datetime import date
from typing import Any

from fastapi import HTTPException, status



def _date_filters(
    column: str, from_date: date | None, to_date: date | None
) -> tuple[list[str], list[Any]]:
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="from_date must be on or before to_date",
        )

    clauses: list[str] = []
    parameters: list[Any] = []
    if from_date is not None:
        clauses.append(f"{column} >= ?")
        parameters.append(from_date)
    if to_date is not None:
        clauses.append(f"{column} < DATEADD(day, 1, ?)")
        parameters.append(to_date)
    return clauses, parameters


def _page_result(
    items: list[dict[str, Any]], total: int, limit: int, offset: int
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }

from datetime import date
from typing import Any

from .. import database
from ..utils import _date_filters, _page_result


class BaseRepository:
    def query(
        self, sql: str, parameters: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        return database._fetch_rows(sql, parameters)

    @staticmethod
    def date_filters(
        column: str, from_date: date | None, to_date: date | None
    ) -> tuple[list[str], list[Any]]:
        return _date_filters(column, from_date, to_date)

    @staticmethod
    def page_result(
        items: list[dict[str, Any]], total: int, limit: int, offset: int
    ) -> dict[str, Any]:
        return _page_result(items, total, limit, offset)

import base64
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterator
from uuid import UUID

import pyodbc
from dotenv import load_dotenv
from fastapi import HTTPException, status

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


def _connection_string() -> str:
    required = ("DB_SERVER", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")

    return (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={_odbc_value(os.environ['DB_SERVER'])};"
        f"DATABASE={_odbc_value(os.environ['DB_NAME'])};"
        f"UID={_odbc_value(os.environ['DB_USER'])};"
        f"PWD={_odbc_value(os.environ['DB_PASSWORD'])};"
        "Encrypt=yes;TrustServerCertificate=yes;Connection Timeout=5;"
    )

@contextmanager
def database_connection() -> Iterator[pyodbc.Connection]:
    try:
        connection = pyodbc.connect(_connection_string(), timeout=5)
    except (pyodbc.Error, RuntimeError) as exc:
        logger.exception("Could not connect to the SoftRestaurant database")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable or not configured",
        ) from exc

    try:
        yield connection
    except pyodbc.Error as exc:
        logger.exception("SoftRestaurant database query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database query failed",
        ) from exc
    finally:
        connection.close()


def _json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, UUID):
        return str(value)
    return value


def _fetch_rows(sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with database_connection() as connection:
        cursor = connection.cursor()
        cursor.execute(sql, *parameters)
        names = [column[0] for column in cursor.description]
        return [
            {name: _json_value(value) for name, value in zip(names, row)}
            for row in cursor.fetchall()
        ]

from .base import BaseRepository


class ServiceRepository(BaseRepository):
    def check_database(self) -> None:
        self.query("SELECT 1 AS connected")

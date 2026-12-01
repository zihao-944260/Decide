"""Create the schema through SQLAlchemy (useful for local SQLite/MySQL)."""

from ..config import get_settings
from .session import Database


def main() -> None:
    settings = get_settings()
    database = Database(settings)
    try:
        database.create_schema()
        print(f"schema ready: {settings.database_url}")
    finally:
        database.dispose()


if __name__ == "__main__":
    main()

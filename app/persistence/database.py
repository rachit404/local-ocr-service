from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def create_database(database_path: Path) -> tuple[object, sessionmaker]:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
    existing_columns = {
        column["name"] for column in inspect(engine).get_columns("jobs")
    } if inspect(engine).has_table("jobs") else set()
    migrations = {
        "output_format": "VARCHAR(32) NOT NULL DEFAULT 'json'",
        "page_range": "TEXT",
        "progress": "INTEGER NOT NULL DEFAULT 0",
    }
    if existing_columns:
        with engine.begin() as connection:
            for name, declaration in migrations.items():
                if name not in existing_columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE jobs ADD COLUMN {name} {declaration}"
                    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    return engine, session_factory

from sqlalchemy import inspect
from sqlalchemy.engine import Engine


def migrate_lecture_ownership(engine: Engine) -> None:
    inspector = inspect(engine)
    if not inspector.has_table("lectures"):
        return
    columns = {column["name"] for column in inspector.get_columns("lectures")}
    if "owner_id" in columns:
        return

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "ALTER TABLE lectures ADD COLUMN owner_id INTEGER "
            "REFERENCES users(id)"
        )
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_lectures_owner_id "
            "ON lectures (owner_id)"
        )


def migrate_lecture_youtube_video_id(engine: Engine) -> None:
    inspector = inspect(engine)
    if not inspector.has_table("lectures"):
        return
    columns = {column["name"] for column in inspector.get_columns("lectures")}
    if "youtube_video_id" in columns:
        return

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "ALTER TABLE lectures ADD COLUMN youtube_video_id VARCHAR(11)"
        )

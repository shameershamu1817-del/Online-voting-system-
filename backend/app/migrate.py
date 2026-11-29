from pathlib import Path

from sqlalchemy import inspect, text

from .db import engine


def apply_migrations() -> None:
    migration_dir = Path(__file__).resolve().parents[1] / "migrations"
    with engine.begin() as connection:
        connection.execute(
            text(
                (migration_dir / "0001_one_ballot_per_voter.sql").read_text(
                    encoding="utf-8"
                )
            )
        )
        tables = inspect(connection).get_table_names()
        if "candidates" not in tables:
            return

        binary_type = "BYTEA" if connection.dialect.name == "postgresql" else "BLOB"
        candidate_columns = {
            "profile_image_data": binary_type,
            "profile_image_mime_type": "VARCHAR(50)",
            "symbol": "VARCHAR(80)",
            "symbol_image_data": binary_type,
            "symbol_image_mime_type": "VARCHAR(50)",
            "department": "VARCHAR(200)",
            "class_name": "VARCHAR(100)",
        }
        existing_candidate_columns = {
            column["name"] for column in inspect(connection).get_columns("candidates")
        }
        for column_name, column_type in candidate_columns.items():
            if column_name not in existing_candidate_columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE candidates ADD COLUMN {column_name} {column_type}"
                )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_candidates_election_symbol "
            "ON candidates (election_id, symbol)"
        )

        if "elections" in tables:
            election_columns = {
                column["name"] for column in inspect(connection).get_columns("elections")
            }
            if "is_demo" not in election_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE elections ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT FALSE"
                )
            connection.execute(
                text(
                    "UPDATE elections SET is_demo = TRUE WHERE "
                    "(title = :active_title AND description = :active_description) OR "
                    "(title = :closed_title AND description = :closed_description)"
                ),
                {
                    "active_title": "Student Council Election",
                    "active_description": (
                        "Demonstration election for fictional student council positions."
                    ),
                    "closed_title": "Completed Student Council Election",
                    "closed_description": (
                        "Fictional completed election with sample results."
                    ),
                },
            )


def main() -> None:
    from .models import Base

    Base.metadata.create_all(bind=engine)
    apply_migrations()
    print("Applied database migrations.")


if __name__ == "__main__":
    main()

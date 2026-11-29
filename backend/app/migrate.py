from pathlib import Path

from sqlalchemy import text

from .db import engine


def main() -> None:
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "0001_one_ballot_per_voter.sql"
    )
    with engine.begin() as connection:
        connection.execute(text(migration.read_text(encoding="utf-8")))
    print("Applied ballot uniqueness migration.")


if __name__ == "__main__":
    main()

from contextlib import closing

import pytest

from services.database.adapter import get_db_adapter


def test_postgres_search_path_enforcement(app):
    """The application schema must take precedence, with no public identity table."""
    with app.app_context(), closing(get_db_adapter()) as adapter:
        if adapter.dialect != "postgres":
            pytest.skip("Test requires PostgreSQLAdapter")
        with adapter.raw_connection.cursor() as cur:
            cur.execute("SHOW search_path")
            search_path = cur.fetchone()[0]
            assert search_path.split(",")[0].strip() == "dbert_internship", f"unexpected search_path {search_path}"
            cur.execute("""
                SELECT table_schema FROM information_schema.tables
                WHERE table_name = 'intern_accounts'
            """)
            schemas = [row[0] for row in cur.fetchall()]
            assert "dbert_internship" in schemas, "intern_accounts is missing from dbert_internship"
            assert "public" not in schemas, "Duplicate intern_accounts found in public schema (FK paradox risk)"

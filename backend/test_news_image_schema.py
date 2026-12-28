"""The host jobs run this checkout against production before production runs this code."""
import os
import sqlite3
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ITEM = ("{'league':'nba','layer':'news','source':'t','headline':'h','body':'','url':'https://e.com/%s',"
        "'published':'','image_url':'https://e.com/a.png'}")


@pytest.fixture
def run(tmp_path):
    path = str(tmp_path / "picks.db")

    def go(code):
        out = subprocess.run([sys.executable, "-c", code], cwd=HERE, env={**os.environ, "LP_DB_PATH": path},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
        assert out.returncode == 0, out.stdout
        return out.stdout

    def rows(sql):
        con = sqlite3.connect(path)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()
    return go, rows


def test_a_job_writes_news_without_changing_the_schema(run):
    go, rows = run
    go("from ingest_league_news.store import upsert; upsert([%s])" % (ITEM % 1))
    assert rows("SELECT headline FROM news_items") == [("h",)]
    assert "image_url" not in {r[1] for r in rows("PRAGMA table_info(news_items)")}
    out = go("import sys; sys.argv=['x','--articles-only']; from ingest_league_news.cli import main; main()")
    assert "SKIPPED" in out
    assert rows("SELECT count(*) FROM news_items") == [(1,)]


def test_the_api_adds_the_column_and_then_images_are_kept(run):
    go, rows = run
    go("import sports_service")
    go("from ingest_league_news.store import upsert; upsert([%s])" % (ITEM % 2))
    assert rows("SELECT image_url FROM news_items") == [("https://e.com/a.png",)]

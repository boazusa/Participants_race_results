#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Route tests for main_web_app.py (Flask) and its templates/index.html page.

The analysis engine is replaced by a fake (see conftest.fake_analyzer_factory) and
every test runs in a temp directory, so the real run_history.json and excel/ folder
are never touched.
"""

import json
import os
from datetime import datetime

import pytest

import main_web_app as web

pytestmark = pytest.mark.flask

CURRENT_YEAR = datetime.now().year

FORM = {
    "event_url": "https://regi.3plus.co.il/events/page/17381",
    "race_name": "לוד",
    "min_age": "40",
    "max_age": "49",
    "gender": "male",
    "race_keyword": "10",
    "category": "10K",
    "years_back": "5",
}


@pytest.fixture
def client(isolated_cwd, monkeypatch, fake_analyzer_factory):
    fake = fake_analyzer_factory()
    monkeypatch.setattr(web, "best_race_results_per_participant", fake)
    web.app.config["TESTING"] = True
    with web.app.test_client() as c:
        c.fake = fake
        yield c


def use_analyzer(client, monkeypatch, cls):
    monkeypatch.setattr(web, "best_race_results_per_participant", cls)
    client.fake = cls


def write_history(entries):
    with open(web.HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)


def read_history():
    with open(web.HISTORY_FILE, encoding="utf-8") as f:
        return json.load(f)


def history_entry(**overrides):
    entry = {
        "id": "run-1",
        "timestamp": "2026-09-19 21:02:16",
        "event_url": "https://regi.3plus.co.il/events/page/1",
        "race_name": "מודיעין",
        "min_age": 50, "max_age": 59, "age_range": "50-59",
        "gender": "female", "race_keyword": "21", "category": "21K",
        "years_back": 3, "file": "excel/old.xlsx",
    }
    entry.update(overrides)
    return entry


# --------------------------------------------------------------------------- GET /

class TestIndexGet:
    def test_renders_form_with_defaults(self, client):
        r = client.get("/")
        html = r.get_data(as_text=True)
        assert r.status_code == 200
        for name in ("event_url", "race_name", "min_age", "max_age", "gender",
                     "race_keyword", "category", "years_back"):
            assert f'name="{name}"' in html
        assert 'value="40"' in html
        assert 'value="49"' in html
        assert 'value="5"' in html
        assert 'id="gender-male" name="gender" value="male" checked' in html
        assert '<option value="10" selected>' in html
        assert '<option value="10K" selected>' in html

    def test_no_results_or_history_sections_when_empty(self, client):
        html = client.get("/").get_data(as_text=True)
        assert 'id="top-results"' not in html
        assert 'id="history-section"' not in html

    def test_uses_new_stylesheet(self, client):
        html = client.get("/").get_data(as_text=True)
        assert "css/app.css" in html
        assert client.get("/static/css/app.css").status_code == 200

    def test_years_back_query_param_prefills(self, client):
        html = client.get("/?years_back=8").get_data(as_text=True)
        assert 'value="8"' in html

    def test_history_is_listed(self, client):
        write_history([history_entry(), history_entry(id="run-2", race_name="לוד")])
        html = client.get("/").get_data(as_text=True)
        assert 'id="history-section"' in html
        assert 'id="history-count">2<' in html
        assert "מודיעין" in html and "לוד" in html
        # rerun form carries edit_id so the old Excel file is replaced
        assert 'name="edit_id" value="run-1"' in html
        assert 'href="/?edit=run-2"' in html

    def test_history_entries_without_id_get_one(self, client):
        entry = history_entry()
        del entry["id"]
        write_history([entry])
        client.get("/")
        assert read_history()[0]["id"]


class TestEditMode:
    def test_edit_prefills_form_and_shows_banner(self, client):
        write_history([history_entry()])
        html = client.get("/?edit=run-1").get_data(as_text=True)
        assert "Loaded a previous run" in html
        assert 'value="https://regi.3plus.co.il/events/page/1"' in html
        assert 'value="מודיעין"' in html
        assert 'value="50"' in html and 'value="59"' in html
        assert 'id="gender-female" name="gender" value="female" checked' in html
        assert '<option value="21" selected>' in html
        assert '<option value="21K" selected>' in html
        assert 'value="3"' in html

    def test_unknown_edit_id_is_ignored(self, client):
        write_history([history_entry()])
        html = client.get("/?edit=does-not-exist").get_data(as_text=True)
        assert "Loaded a previous run" not in html
        assert 'value="40"' in html


# --------------------------------------------------------------------------- POST /

class TestIndexPost:
    def test_successful_run_shows_results(self, client):
        r = client.post("/", data=FORM)
        html = r.get_data(as_text=True)
        assert r.status_code == 200
        assert 'id="top-results"' in html
        assert "Top 10" in html and "לוד" in html
        assert "Best 10K · Men 40–49" in html

    def test_stats(self, client, best_results_df):
        html = client.post("/", data=FORM).get_data(as_text=True)
        avg = web.format_seconds(best_results_df["תוצאה מיטבית_שניות"].mean())
        for value in ("35:10", avg, "37:44"):   # fastest, average, 3rd place
            assert f'<div class="stat-value">{value}</div>' in html
        assert '<div class="stat-value">4</div>' in html

    def test_results_table_has_rank_column_and_hebrew_headers(self, client):
        html = client.post("/", data=FORM).get_data(as_text=True)
        assert 'class="dataframe data-table results-table"' in html
        assert "<th>#</th>" in html
        for header in ("שם פרטי", "שם משפחה", "מרוץ", "תאריך", "תוצאה", "קצב לק״מ"):
            assert f"<th>{header}</th>" in html
        assert "<td>1</td>" in html and "<td>4</td>" in html

    def test_top_10_only(self, client, monkeypatch, fake_analyzer_factory, best_results_df):
        import pandas as pd
        many = pd.concat([best_results_df] * 4, ignore_index=True)   # 16 rows
        use_analyzer(client, monkeypatch, fake_analyzer_factory(results=many))
        html = client.post("/", data=FORM).get_data(as_text=True)
        assert "<td>10</td>" in html
        assert "<td>11</td>" not in html
        assert '<div class="stat-value">16</div>' in html

    def test_passes_parameters_to_engine(self, client):
        client.post("/", data=dict(FORM, years_back="3", gender="female", race_keyword="21",
                                   category="21K"))
        run = client.fake.instances[-1]
        assert run.url == FORM["event_url"]
        assert run.race_name == "לוד"
        assert run.excel_path is True
        assert run.years_back == 3
        assert run.filter_kwargs == {
            "min_year": CURRENT_YEAR - 49, "max_year": CURRENT_YEAR - 40,
            "gender": "female", "race_keyword": "21",
        }
        assert run.category == "21K"

    def test_form_keeps_submitted_values(self, client):
        html = client.post("/", data=dict(FORM, min_age="50", max_age="59", gender="female")) \
                     .get_data(as_text=True)
        assert 'value="https://regi.3plus.co.il/events/page/17381"' in html
        assert 'value="50"' in html and 'value="59"' in html
        assert 'id="gender-female" name="gender" value="female" checked' in html
        assert "Loaded a previous run" not in html   # not an edit

    def test_saves_history(self, client):
        client.post("/", data=FORM)
        history = read_history()
        assert len(history) == 1
        h = history[0]
        assert h["race_name"] == "לוד"
        assert h["age_range"] == "40-49"
        assert h["category"] == "10K"
        assert h["id"]
        assert os.path.exists(h["file"])

    def test_history_capped_at_50(self, client):
        write_history([history_entry(id=f"old-{i}") for i in range(50)])
        client.post("/", data=FORM)
        history = read_history()
        assert len(history) == 50
        assert history[0]["race_name"] == "לוד"
        assert history[-1]["id"] == "old-48"

    def test_rerun_deletes_old_excel(self, client, isolated_cwd):
        os.makedirs("excel", exist_ok=True)
        old = "excel/old_לוד.xlsx"
        open(old, "w").close()
        write_history([history_entry(id="run-1", file=old)])

        client.post("/", data=dict(FORM, edit_id="run-1"))

        assert not os.path.exists(old)

    def test_download_link_points_to_new_file(self, client):
        html = client.post("/", data=FORM).get_data(as_text=True)
        path = read_history()[0]["file"]
        assert os.path.exists(path)
        assert "/download?path=excel/" in html

    def test_no_results_shows_error_and_keeps_form(self, client, monkeypatch, fake_analyzer_factory):
        use_analyzer(client, monkeypatch, fake_analyzer_factory(results=None))
        html = client.post("/", data=FORM).get_data(as_text=True)
        assert "No runners found for the selected filters." in html
        assert 'id="top-results"' not in html
        assert 'value="לוד"' in html

    def test_progress_reset_after_run(self, client):
        client.post("/", data=FORM)
        assert web.progress_state == {"current_name": "", "step": 1}


# --------------------------------------------------------------------------- other routes

class TestOtherRoutes:
    def test_progress_endpoint(self, client, monkeypatch):
        monkeypatch.setattr(web, "progress_state", {"current_name": "דני כהן - 35:10", "step": 3})
        assert client.get("/progress").get_json() == {"current_name": "דני כהן - 35:10", "step": 3}

    def test_progress_callback_updates_state(self, client, monkeypatch):
        seen = []

        def spy_results(self, category):
            self.progress_callback("רון לוי - 36:02", 3)
            seen.append(dict(web.progress_state))
            return None

        cls = client.fake
        monkeypatch.setattr(cls, "best_results_for_category", spy_results)
        client.post("/", data=FORM)
        assert seen == [{"current_name": "רון לוי - 36:02", "step": 3}]

    def test_delete_history(self, client):
        write_history([history_entry(id="a"), history_entry(id="b")])
        r = client.delete("/delete_history/a")
        assert r.get_json() == {"success": True}
        assert [h["id"] for h in read_history()] == ["b"]

    def test_delete_unknown_id_is_harmless(self, client):
        write_history([history_entry(id="a")])
        assert client.delete("/delete_history/zzz").get_json() == {"success": True}
        assert len(read_history()) == 1

    def test_download(self, client, isolated_cwd, monkeypatch):
        # send_file resolves relative paths against app.root_path (the project
        # folder), not the working directory the Excel files were written to.
        monkeypatch.setattr(web.app, "root_path", str(isolated_cwd))
        os.makedirs("excel", exist_ok=True)
        with open("excel/file.xlsx", "wb") as f:
            f.write(b"data")
        r = client.get("/download?path=excel/file.xlsx")
        assert r.status_code == 200
        assert r.data == b"data"
        assert "attachment" in r.headers["Content-Disposition"]

    @pytest.mark.xfail(strict=True, reason="KNOWN ISSUE: /download serves any path, "
                                           "e.g. login_info/login.ini (credentials)")
    def test_download_refuses_files_outside_excel_dir(self, client, isolated_cwd, monkeypatch):
        monkeypatch.setattr(web.app, "root_path", str(isolated_cwd))
        os.makedirs("login_info", exist_ok=True)
        with open("login_info/login.ini", "w") as f:
            f.write("[login]\npassword = secret\n")
        r = client.get("/download?path=login_info/login.ini")
        assert r.status_code in (400, 403, 404)


# --------------------------------------------------------------------------- helpers

class TestHelpers:
    @pytest.mark.parametrize("value, expected", [
        (2110, "35:10"), (3725, "01:02:05"), ("35:10", "35:10"), ("", ""), (None, ""), ("x", ""),
    ])
    def test_format_seconds(self, value, expected):
        assert web.format_seconds(value) == expected

    def test_clean_timedelta(self):
        import pandas as pd
        assert web.clean_timedelta(pd.Timedelta(seconds=2110)) == "35:10"
        assert web.clean_timedelta(pd.Timedelta(seconds=3725)) == "01:02:05"
        assert web.clean_timedelta(pd.NaT) == ""

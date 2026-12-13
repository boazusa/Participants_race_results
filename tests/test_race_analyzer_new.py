#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unit tests for backend/race_analyzer_new.py — the RaceView-based engine used by
both main_web_app.py and main_gui_app.py.

No network access: RaceViewAPI.login is patched, the RaceView search is replaced
by a fake API, and event pages are served by requests_mock.
"""

import os
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

import backend.race_analyzer_new as ran
from backend.raceview_api import RaceViewEngine

CURRENT_YEAR = datetime.now().year


# --------------------------------------------------------------------------- fixtures

@pytest.fixture
def make_analyzer(isolated_cwd, monkeypatch):
    """Create a real analyzer without logging in to RaceView."""
    monkeypatch.setattr(ran.RaceViewAPI, "login", lambda self: "test-token")

    def make(url="https://regi.3plus.co.il/events/page/17381", **kwargs):
        return ran.best_race_results_per_participant(url, **kwargs)

    return make


class FakeAPI:
    """Stands in for RaceViewAPI.search_runner."""

    def __init__(self, results_by_name=None, error=None):
        self.results_by_name = results_by_name or {}
        self.error = error
        self.searched = []

    def search_runner(self, full_name):
        self.searched.append(full_name)
        if self.error:
            raise self.error
        return {"data": {"results": self.results_by_name.get(full_name, [])}}


def raceview_result(year, distance, personal_time, result=None, event="מרוץ"):
    return {
        "date": f"{year}-03-01T08:00:00",
        "distance": distance,
        "personal_time": personal_time,
        "result": result if result is not None else personal_time,
        "event_name": event,
    }


@pytest.fixture
def participants_df():
    """Participants table shaped like a 3plus / RealTiming scrape."""
    return pd.DataFrame({
        "שם פרטי": ["דני", "רון", "שרה", "אבי", "גל", "משה"],
        "שם משפחה": ["כהן", "לוי", "מזרחי", "פרץ", "ברק", "אלון"],
        "שנת לידה": ["1980", "15/03/1985", 1978, "1990", "03/1982", None],
        "מגדר": ["male", "male", "female", "male", "male", "male"],
        "מקצה": ['10 ק"מ', '10 ק"מ', '10 ק"מ', '10 ק"מ', '5 ק"מ', '10 ק"מ'],
    })


# --------------------------------------------------------------------------- construction

class TestConstruction:
    def test_logs_in_once_and_builds_engine(self, isolated_cwd, monkeypatch):
        calls = []
        monkeypatch.setattr(ran.RaceViewAPI, "login", lambda self: calls.append(1))
        a = ran.best_race_results_per_participant("https://regi.3plus.co.il/events/page/1")
        assert calls == [1]
        assert isinstance(a.engine, RaceViewEngine)

    def test_strips_view_source_prefix(self, make_analyzer):
        a = make_analyzer("view-source:https://regi.shvoong.co.il/shvoong/page/17720")
        assert a.url == "https://regi.shvoong.co.il/shvoong/page/17720"

    def test_creates_excel_dir(self, make_analyzer, isolated_cwd):
        make_analyzer()
        assert (isolated_cwd / "excel").is_dir()

    def test_stores_options(self, make_analyzer):
        cb = lambda *a: None
        a = make_analyzer(race_name="לוד", excel_path=True, years_back=3, progress_callback=cb)
        assert (a.race_name, a.excel_path, a.years_back, a.progress_callback) == ("לוד", True, 3, cb)


# --------------------------------------------------------------------------- helpers

class TestNormalizeYear:
    @pytest.mark.parametrize("value, expected", [
        (1980, 1980),
        (1980.0, 1980),
        ("1980", 1980),
        ("  1980  ", 1980),
        ("15/03/1980", 1980),
        ("03/1985", 1985),
        ("15/03/85", 1985),   # 2-digit year > 25 -> 1900s
        ("15/03/05", 2005),   # 2-digit year <= 25 -> 2000s
        ("abc", None),
        ("15/03/abc", None),
        (None, None),
        (np.nan, None),
    ])
    def test_values(self, value, expected):
        assert ran.best_race_results_per_participant.normalize_year(value) == expected


class TestNormalizeDistance:
    @pytest.mark.parametrize("value, expected", [
        ('10 ק"מ', "10K"),
        ('10ק"מ', "10K"),
        ("9800", "10K"),
        ("10000", "10K"),
        ("21097", "21K"),
        ("חצי מרתון", "21K"),
        ("חצי מרתון תחרותי", "21K"),
        ("42195", "42K"),
        ("15 km", "15K"),
        ('5 ק"מ', "5K"),
    ])
    def test_known(self, value, expected):
        assert ran.best_race_results_per_participant.normalize_distance(value) == expected

    @pytest.mark.parametrize("value", ["", "   ", None, np.nan, "2 km", "25"])
    def test_unknown_is_nan(self, value):
        assert pd.isna(ran.best_race_results_per_participant.normalize_distance(value))


class TestChooseBestTimeString:
    def test_prefers_personal_time(self):
        row = {"זמן אישי": "00:41:10", "תוצאה": "00:41:30"}
        assert ran.best_race_results_per_participant.choose_best_time_string(row) == "00:41:10"

    @pytest.mark.parametrize("empty", ["00:00:00", "0", "", "NaT", "None"])
    def test_falls_back_to_result(self, empty):
        row = {"זמן אישי": empty, "תוצאה": "00:41:30"}
        assert ran.best_race_results_per_participant.choose_best_time_string(row) == "00:41:30"

    def test_nothing_valid(self):
        assert ran.best_race_results_per_participant.choose_best_time_string({}) == ""


class TestFormatSeconds:
    @pytest.mark.parametrize("value, expected", [
        (2110, "35:10"),
        (2110.9, "35:10"),
        (3725, "01:02:05"),
        ("35:10", "35:10"),     # already formatted -> unchanged
        ("2110", "35:10"),
        ("", ""),
        (None, ""),
        (np.nan, ""),
        ("abc", ""),
    ])
    def test_values(self, value, expected):
        assert ran.format_seconds(value) == expected


# --------------------------------------------------------------------------- scraping

class TestScrapeDispatch:
    @pytest.mark.parametrize("url, method", [
        ("https://www.realtiming.co.il/events/1242/list", "scrape_realtiming_participants_table"),
        ("https://regi.3plus.co.il/events/page/17381", "scrape_3plus_participants_table"),
        ("https://regi.shvoong.co.il/shvoong/page/17720", "scrape_3plus_participants_table"),
        ("https://ashkelon.runisrael.org.il/page", "scrape_3plus_participants_table"),
        ("https://www.matnasmodiin.org.il/html5/UAPI.TAF?get=209", "scrape_modiin_participants_table"),
    ])
    def test_routes_by_url(self, make_analyzer, monkeypatch, url, method):
        a = make_analyzer(url)
        marker = pd.DataFrame({"x": [1]})
        monkeypatch.setattr(a, method, lambda *args, **kw: marker)
        assert a.scrape_participants_table() is marker
        assert a.participants_table_df is marker

    def test_unknown_url_raises(self, make_analyzer):
        a = make_analyzer("https://example.com/event")
        with pytest.raises(ValueError, match="Unknown event URL"):
            a.scrape_participants_table()


class TestScrape3plus:
    URL = "https://regi.3plus.co.il/events/page/17381"

    HTML = """
    <html><body>
      <table id="m_ph4wp1_tblData">
        <thead><tr><th>שם פרטי</th><th>שם משפחה</th><th>שנת לידה</th></tr></thead>
        <tbody>
          <tr><td>דני</td><td>כהן</td><td>1980</td></tr>
          <tr><td> רון </td><td>לוי</td><td>1985</td></tr>
        </tbody>
      </table>
    </body></html>
    """

    def test_parses_table(self, make_analyzer, requests_mock):
        requests_mock.get(self.URL, text=self.HTML)
        df = make_analyzer(self.URL).scrape_3plus_participants_table()
        assert list(df.columns) == ["שם פרטי", "שם משפחה", "שנת לידה"]
        assert df.values.tolist() == [["דני", "כהן", "1980"], ["רון", "לוי", "1985"]]

    def test_ashkelon_table_id(self, make_analyzer, requests_mock):
        requests_mock.get(self.URL, text=self.HTML.replace("m_ph4wp1_tblData", "m_ph3wp1_tblData"))
        assert len(make_analyzer(self.URL).scrape_3plus_participants_table()) == 2

    def test_missing_table_raises(self, make_analyzer, requests_mock):
        requests_mock.get(self.URL, text="<html><body>nothing</body></html>")
        with pytest.raises(ValueError, match="Participants table not found"):
            make_analyzer(self.URL).scrape_3plus_participants_table()

    def test_http_error_raises(self, make_analyzer, requests_mock):
        import requests
        requests_mock.get(self.URL, status_code=500)
        with pytest.raises(requests.HTTPError):
            make_analyzer(self.URL).scrape_3plus_participants_table()


# --------------------------------------------------------------------------- filtering

class TestGetFilteredNames:
    def test_filters_by_birth_year_gender_and_race(self, make_analyzer, participants_df):
        a = make_analyzer()
        a.participants_table_df = participants_df
        names = a.get_filtered_names(min_year=1979, max_year=1989, gender="male", race_keyword="10")
        # שרה: female; אבי: 1990; גל: 5K; משה: no birth year
        assert names == [("דני", "כהן"), ("רון", "לוי")]
        assert a.names_list == names

    def test_remembers_year_range_for_file_name(self, make_analyzer, participants_df):
        a = make_analyzer()
        a.participants_table_df = participants_df
        a.get_filtered_names(min_year=1976, max_year=1986, gender="male", race_keyword="10")
        assert (a.min_year_param, a.max_year_param) == (1976, 1986)

    def test_no_matches_returns_empty_list(self, make_analyzer, participants_df):
        a = make_analyzer()
        a.participants_table_df = participants_df
        assert a.get_filtered_names(min_year=2000, max_year=2005, gender="male", race_keyword="10") == []

    def test_realtiming_uses_same_filter(self, make_analyzer, participants_df):
        a = make_analyzer("https://www.realtiming.co.il/events/1242/list")
        a.participants_table_df = participants_df
        names = a.get_filtered_names(min_year=1970, max_year=1990, gender="female", race_keyword="10")
        assert names == [("שרה", "מזרחי")]

    def test_shvoong_maps_21_to_half_marathon(self, make_analyzer):
        a = make_analyzer("https://regi.shvoong.co.il/shvoong/page/17720")
        a.participants_table_df = pd.DataFrame({
            "שם פרטי": ["דני", "רון"],
            "שם משפחה": ["כהן", "לוי"],
            "מקצה": ["חצי מרתון תחרותי", '10 ק"מ'],
        })
        assert a.get_filtered_names(race_keyword="21") == [("דני", "כהן")]

    def test_shvoong_standard_category(self, make_analyzer):
        a = make_analyzer("https://regi.shvoong.co.il/shvoong/page/17720")
        a.participants_table_df = pd.DataFrame({
            "שם פרטי": ["דני", "רון"],
            "שם משפחה": ["כהן", "לוי"],
            "מקצה": ['10 ק"מ', '5 ק"מ'],
        })
        assert a.get_filtered_names(race_keyword="5K") == [("רון", "לוי")]


# --------------------------------------------------------------------------- best results

class TestFetchBestResult:
    def _with_api(self, analyzer, api, callback_log=None):
        analyzer.engine = RaceViewEngine(api)
        if callback_log is not None:
            analyzer.progress_callback = lambda name, step: callback_log.append((name, step))
        return analyzer

    def test_picks_fastest_matching_result(self, make_analyzer):
        log = []
        api = FakeAPI({"דני כהן": [
            raceview_result(CURRENT_YEAR - 1, 10000, 2250),
            raceview_result(CURRENT_YEAR - 2, 9900, 2110, event="הכי מהיר"),   # within 200 m
            raceview_result(CURRENT_YEAR - 1, 21000, 1500),                   # wrong distance
            raceview_result(CURRENT_YEAR - 9, 10000, 2000),                   # too old
        ]})
        a = self._with_api(make_analyzer(), api, log)

        best = a.fetch_best_result("דני", "כהן", "10K", years_back=5)

        assert best["תוצאה מיטבית"] == "35:10"
        assert best["תוצאה מיטבית_שניות"] == 2110
        assert best["event_name"] == "הכי מהיר"
        assert (best["שם פרטי"], best["שם משפחה"]) == ("דני", "כהן")
        assert log == [("דני כהן - 35:10", 3)]

    def test_result_used_when_personal_time_missing(self, make_analyzer):
        api = FakeAPI({"דני כהן": [raceview_result(CURRENT_YEAR, 10000, None, result=2400)]})
        best = self._with_api(make_analyzer(), api).fetch_best_result("דני", "כהן", "10K")
        assert best["תוצאה מיטבית"] == "40:00"

    def test_no_results(self, make_analyzer):
        log = []
        a = self._with_api(make_analyzer(), FakeAPI(), log)
        assert a.fetch_best_result("אין", "כזה", "10K") is None
        assert log == [("אין כזה - No results", 3)]

    def test_no_results_in_window(self, make_analyzer):
        log = []
        api = FakeAPI({"דני כהן": [raceview_result(CURRENT_YEAR - 10, 10000, 2110)]})
        a = self._with_api(make_analyzer(), api, log)
        assert a.fetch_best_result("דני", "כהן", "10K", years_back=5) is None
        assert log == [("דני כהן - No results", 3)]

    def test_api_error_is_reported_not_raised(self, make_analyzer):
        log = []
        a = self._with_api(make_analyzer(), FakeAPI(error=RuntimeError("boom")), log)
        assert a.fetch_best_result("דני", "כהן", "10K") is None
        assert log == [("דני כהן - Error", 3)]


class TestBestResultsForCategory:
    def _fake_fetch(self, times):
        def fetch(first_name, last_name, category, years_back=5):
            seconds = times.get((first_name, last_name))
            if seconds is None:
                return None
            return pd.Series({
                "שם פרטי": first_name, "שם משפחה": last_name,
                "תוצאה מיטבית": ran.format_seconds(seconds), "תוצאה מיטבית_שניות": seconds,
            })
        return fetch

    def test_sorted_fastest_first(self, make_analyzer, monkeypatch):
        a = make_analyzer(race_name="לוד")
        a.names_list = [("א", "1"), ("ב", "2"), ("ג", "3"), ("ד", "4")]
        monkeypatch.setattr(a, "fetch_best_result", self._fake_fetch(
            {("א", "1"): 2400, ("ב", "2"): 2110, ("ג", "3"): None, ("ד", "4"): 2250}))

        df = a.best_results_for_category("10K")

        assert df["שם פרטי"].tolist() == ["ב", "ד", "א"]
        assert df["תוצאה מיטבית"].tolist() == ["35:10", "37:30", "40:00"]

    def test_passes_years_back(self, make_analyzer, monkeypatch):
        seen = []
        a = make_analyzer(years_back=3)
        a.names_list = [("א", "1")]
        monkeypatch.setattr(a, "fetch_best_result",
                            lambda f, l, c, years_back: seen.append((c, years_back)))
        a.best_results_for_category("21K")
        assert seen == [("21K", 3)]

    def test_writes_excel_with_age_range_in_name(self, make_analyzer, monkeypatch, isolated_cwd):
        a = make_analyzer(race_name="לוד", excel_path=True)
        a.names_list = [("א", "1")]
        a.min_year_param, a.max_year_param = CURRENT_YEAR - 49, CURRENT_YEAR - 40
        monkeypatch.setattr(a, "fetch_best_result", self._fake_fetch({("א", "1"): 2110}))

        a.best_results_for_category("10K")

        files = os.listdir(isolated_cwd / "excel")
        assert len(files) == 1
        assert files[0].endswith("_לוד_best_results_10K_40-49.xlsx")
        saved = pd.read_excel(isolated_cwd / "excel" / files[0])
        assert saved["תוצאה מיטבית"].tolist() == ["35:10"]

    def test_no_excel_when_disabled(self, make_analyzer, monkeypatch, isolated_cwd):
        a = make_analyzer(race_name="לוד", excel_path=None)
        a.names_list = [("א", "1")]
        monkeypatch.setattr(a, "fetch_best_result", self._fake_fetch({("א", "1"): 2110}))
        a.best_results_for_category("10K")
        assert os.listdir(isolated_cwd / "excel") == []

    def test_nobody_found_returns_none(self, make_analyzer, monkeypatch, isolated_cwd):
        a = make_analyzer(race_name="לוד", excel_path=True)
        a.names_list = [("א", "1"), ("ב", "2")]
        monkeypatch.setattr(a, "fetch_best_result", self._fake_fetch({}))
        assert a.best_results_for_category("10K") is None
        assert os.listdir(isolated_cwd / "excel") == []

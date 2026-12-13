#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unit tests for backend/raceview_api.py (RaceView API client + result engine).
HTTP calls are intercepted with requests_mock; nothing reaches the network.
"""

from datetime import datetime
from urllib.parse import quote

import pandas as pd
import pytest

from backend.raceview_api import RaceViewAPI, RaceViewEngine

BASE = RaceViewAPI.BASE_URL
LOGIN_URLS = [
    f"{BASE}/api/v2.0/user/login/",
    f"{BASE}/api/v2.0/user/login",
    f"{BASE}/api/v2/user/login/",
    f"{BASE}/api/v2/user/login",
]
CURRENT_YEAR = datetime.now().year


@pytest.fixture
def api():
    return RaceViewAPI(email="runner@example.com", password="secret", api_key="KEY")


# --------------------------------------------------------------------------- login

class TestLogin:
    @pytest.mark.parametrize("key", ["token", "Token", "access_token"])
    def test_reads_token_key_variants(self, api, requests_mock, key):
        requests_mock.post(LOGIN_URLS[0], json={key: "abc"})
        assert api.login() == "abc"
        assert api.token == "abc"

    def test_sends_credentials_and_api_key(self, api, requests_mock):
        m = requests_mock.post(LOGIN_URLS[0], json={"token": "abc"})
        api.login()
        req = m.last_request
        assert req.headers["X-API-KEY"] == "KEY"
        assert req.json() == {"email": "runner@example.com", "cred": "secret"}

    def test_falls_back_to_next_url(self, api, requests_mock):
        requests_mock.post(LOGIN_URLS[0], status_code=404)
        requests_mock.post(LOGIN_URLS[1], status_code=500)
        requests_mock.post(LOGIN_URLS[2], json={"token": "third"})
        assert api.login() == "third"

    def test_all_urls_fail(self, api, requests_mock):
        for url in LOGIN_URLS:
            requests_mock.post(url, status_code=401)
        with pytest.raises(Exception, match="Could not login"):
            api.login()


# --------------------------------------------------------------------------- search

class TestSearchRunner:
    def _search_url(self, name, token):
        return f"{BASE}/api/v2.0/results/search/{quote(name)}?token={token}"

    def test_logs_in_first_when_no_token(self, api, requests_mock):
        requests_mock.post(LOGIN_URLS[0], json={"token": "abc"})
        payload = {"data": {"results": [{"result": 2110}]}}
        m = requests_mock.post(self._search_url("דני כהן", "abc"), json=payload)

        assert api.search_runner("דני כהן") == payload
        assert m.called
        assert m.last_request.json() == {"search_type": 1}

    def test_reuses_existing_token(self, api, requests_mock):
        api.token = "existing"
        login = requests_mock.post(LOGIN_URLS[0], json={"token": "new"})
        requests_mock.post(self._search_url("דני כהן", "existing"), json={"data": {"results": []}})
        api.search_runner("דני כהן")
        assert not login.called

    def test_http_error_returns_empty_results(self, api, requests_mock):
        api.token = "abc"
        requests_mock.post(self._search_url("דני כהן", "abc"), status_code=500)
        assert api.search_runner("דני כהן") == {"data": {"results": []}}


# --------------------------------------------------------------------------- engine

class FakeAPI:
    def __init__(self, response):
        self.response = response

    def search_runner(self, full_name):
        return self.response


def results_df(rows):
    return pd.DataFrame(rows, columns=["date", "distance", "personal_time", "result"])


class TestEngine:
    def test_get_runner_results(self):
        engine = RaceViewEngine(FakeAPI({"data": {"results": [{"a": 1}]}}))
        assert engine.get_runner_results("x") == [{"a": 1}]

    @pytest.mark.parametrize("response", [None, {}, {"data": {}}])
    def test_get_runner_results_empty(self, response):
        assert RaceViewEngine(FakeAPI(response)).get_runner_results("x") == []

    def test_filter_by_years(self):
        df = results_df([
            (f"{CURRENT_YEAR}-01-10", 10000, 2100, 2100),
            (f"{CURRENT_YEAR - 5}-06-01", 10000, 2200, 2200),   # boundary: kept
            (f"{CURRENT_YEAR - 6}-06-01", 10000, 2000, 2000),   # too old
            ("not a date", 10000, 1900, 1900),                  # unparseable: dropped
        ])
        out = RaceViewEngine(None).filter_by_years(df, years_back=5)
        assert out["personal_time"].tolist() == [2100, 2200]

    @pytest.mark.parametrize("category, kept", [
        ("10K", [9800, 10000, 10200]),
        ("5K", [5000]),
        ("21K", [21097]),
        ("42K", [42195]),
    ])
    def test_filter_by_distance_tolerance(self, category, kept):
        df = results_df([("2026-01-01", d, 1, 1) for d in [5000, 9799, 9800, 10000, 10200, 10201, 21097, 42195]])
        assert RaceViewEngine(None).filter_by_distance(df, category)["distance"].tolist() == kept

    def test_filter_by_distance_unknown_category(self):
        df = results_df([("2026-01-01", 10000, 1, 1)])
        assert RaceViewEngine(None).filter_by_distance(df, "7K").empty

    def test_pick_best_prefers_personal_time_then_result(self):
        df = results_df([
            ("2026-01-01", 10000, 2300, 2350),
            ("2026-01-02", 10000, None, 2150),     # falls back to result
            ("2026-01-03", 10000, "bad", "bad"),   # unusable
        ])
        best = RaceViewEngine(None).pick_best_result(df)
        assert best["best_time"] == 2150
        assert best["date"] == "2026-01-02"

    def test_pick_best_none_when_no_valid_times(self):
        df = results_df([("2026-01-01", 10000, None, None)])
        assert RaceViewEngine(None).pick_best_result(df) is None

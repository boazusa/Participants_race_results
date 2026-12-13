#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests for main_gui_app.py (Tkinter desktop app).

- History/format helpers are tested directly.
- The GUI is built in a hidden (withdrawn) Tk root; dialogs are replaced by
  recorders and the worker thread runs synchronously, so tests are deterministic.
- The analysis engine is the fake from conftest.fake_analyzer_factory.

GUI tests are marked `gui` and are skipped automatically when no display is
available (e.g. a headless Linux CI runner): `pytest -m "not gui"` skips them too.
"""

import json
import os
import tkinter as tk
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

import main_gui_app as g

CURRENT_YEAR = datetime.now().year


def read_history():
    with open(g.HISTORY_FILE, encoding="utf-8") as f:
        return json.load(f)


def write_history(entries):
    with open(g.HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)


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


# =========================================================================== helpers

class TestHistoryPersistence:
    def test_load_missing_file(self, isolated_cwd):
        assert g.load_history() == []

    def test_load_corrupt_file(self, isolated_cwd):
        with open(g.HISTORY_FILE, "w") as f:
            f.write("{not json")
        assert g.load_history() == []

    def test_save_adds_id_and_puts_newest_first(self, isolated_cwd):
        g.save_history({"race_name": "a"})
        g.save_history({"race_name": "b"})
        history = read_history()
        assert [h["race_name"] for h in history] == ["b", "a"]
        assert all(h["id"] for h in history)
        assert history[0]["id"] != history[1]["id"]

    def test_save_caps_at_50(self, isolated_cwd):
        write_history([history_entry(id=str(i)) for i in range(50)])
        g.save_history({"race_name": "new"})
        history = read_history()
        assert len(history) == 50
        assert history[0]["race_name"] == "new"
        assert history[-1]["id"] == "48"

    def test_load_backfills_missing_ids_and_persists(self, isolated_cwd):
        entry = history_entry()
        del entry["id"]
        write_history([entry])
        loaded = g.load_history()
        assert loaded[0]["id"]
        assert read_history()[0]["id"] == loaded[0]["id"]

    def test_delete(self, isolated_cwd):
        write_history([history_entry(id="a"), history_entry(id="b")])
        g.delete_history("a")
        assert [h["id"] for h in read_history()] == ["b"]

    def test_save_keeps_hebrew_readable(self, isolated_cwd):
        g.save_history({"race_name": "מודיעין"})
        with open(g.HISTORY_FILE, encoding="utf-8") as f:
            assert "מודיעין" in f.read()


class TestFormatters:
    @pytest.mark.parametrize("value, expected", [
        ("2026-02-20 08:00:00", "2026-02-20"),
        ("2026-02-20T08:00:00", "2026-02-20"),
        (pd.Timestamp("2025-11-01 07:30"), "2025-11-01"),
        (datetime(2024, 1, 2, 3, 4), "2024-01-02"),
        ("", ""),
        (None, ""),
        (np.nan, ""),
        ("not a date", "not a date"),
    ])
    def test_format_date_only(self, value, expected):
        assert g.format_date_only(value) == expected

    @pytest.mark.parametrize("value, expected", [
        (2110, "35:10"), (3725, "01:02:05"), (None, "—"), (np.nan, "—"),
    ])
    def test_format_seconds(self, value, expected):
        assert g.format_seconds(value) == expected

    @pytest.mark.parametrize("value, expected", [
        (0, "00:00.0"), (5.25, "00:05.2"), (65.3, "01:05.3"), (3600, "60:00.0"),
    ])
    def test_format_elapsed(self, value, expected):
        assert g.format_elapsed(value) == expected


# =========================================================================== GUI

class Recorder:
    """Replaces a messagebox / filedialog function and records its calls."""

    def __init__(self, return_value=None):
        self.calls = []
        self.return_value = return_value

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        return self.return_value


class SyncThread:
    """threading.Thread stand-in that runs the target immediately on start()."""

    def __init__(self, target=None, args=(), kwargs=None, **_):
        self.target, self.args, self.kwargs = target, args, kwargs or {}
        self.daemon = False

    def start(self):
        self.target(*self.args, **self.kwargs)


@pytest.fixture(scope="session")
def tk_root():
    """
    One hidden Tk interpreter for the whole session. Creating a fresh tk.Tk() per
    test intermittently fails on Windows ("Can't find a usable tk.tcl"), so each
    test gets its own Toplevel instead.
    """
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"No display available for Tk: {e}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def gui(tk_root, isolated_cwd, monkeypatch, fake_analyzer_factory):
    root = tk.Toplevel(tk_root)
    root.withdraw()

    dialogs = {
        "showerror": Recorder(), "showinfo": Recorder(), "askyesno": Recorder(True),
    }
    for name, rec in dialogs.items():
        monkeypatch.setattr(g.messagebox, name, rec)
    monkeypatch.setattr(g.threading, "Thread", SyncThread)
    monkeypatch.setattr(g, "best_race_results_per_participant", fake_analyzer_factory())

    app = g.RaceAnalyzerGUI(root)
    app.dialogs = dialogs
    app.pump = lambda: [root.update() for _ in range(3)]
    yield app
    try:
        root.destroy()
    except tk.TclError:
        pass


def fill_form(app, url="https://regi.3plus.co.il/events/page/17381", race="לוד",
              min_age="40", max_age="49", years="5"):
    for entry, value in ((app.event_url_entry, url), (app.race_name_entry, race),
                         (app.min_age_entry, min_age), (app.max_age_entry, max_age),
                         (app.years_back_entry, years)):
        app._set_entry(entry, value)


def errors(app):
    """Messages (not titles) of every error dialog shown: showerror(title, message)."""
    return [args[1] for args in app.dialogs["showerror"].calls]


@pytest.mark.gui
class TestInitialState:
    def test_defaults(self, gui):
        assert gui.current_page == "analysis"
        assert gui.min_age_entry.get() == "40"
        assert gui.max_age_entry.get() == "49"
        assert gui.years_back_entry.get() == "5"
        assert (gui.gender_var.get(), gui.race_keyword_var.get(), gui.category_var.get()) == \
               ("male", "10", "10K")
        assert str(gui.download_button["state"]) == "disabled"
        assert gui.state_badge["text"] == "Idle"
        assert gui.status_label["text"] == "Ready"

    def test_empty_states_visible(self, gui):
        gui.pump()
        assert gui.results_empty.winfo_manager() == "place"
        assert gui.history_empty.winfo_manager() == "place"

    def test_navigation(self, gui):
        for page in ("results", "history", "analysis"):
            gui.show_page(page)
            assert gui.current_page == page
            _, _, bar = gui.nav_items[page]
            assert bar["bg"] == g.C["primary"]


@pytest.mark.gui
class TestFormControls:
    def test_preset_sets_ages_and_highlights_chip(self, gui):
        gui.set_age_range(50, 59)
        assert (gui.min_age_entry.get(), gui.max_age_entry.get()) == ("50", "59")
        active = [a + "-" + b for btn, a, b in gui.preset_buttons
                  if str(btn["style"]) == "ChipActive.TButton"]
        assert active == ["50-59"]

    def test_custom_range_has_no_active_chip(self, gui):
        fill_form(gui, min_age="41", max_age="47")
        gui._sync_presets()
        assert all(str(btn["style"]) == "Chip.TButton" for btn, _, _ in gui.preset_buttons)

    def test_gender_toggle(self, gui):
        gui.gender_var.set("female")
        assert str(gui.gender_buttons["female"]["style"]) == "SegActive.TButton"
        assert str(gui.gender_buttons["male"]["style"]) == "Seg.TButton"

    def test_disable_and_reenable_form(self, gui):
        gui.set_form_enabled(False)
        assert str(gui.event_url_entry["state"]) == "disabled"
        combos = [w for w in gui.form_widgets if isinstance(w, g.ttk.Combobox)]
        assert combos and all(str(c["state"]) == "disabled" for c in combos)

        gui.set_form_enabled(True)
        assert str(gui.event_url_entry["state"]) == "normal"
        # comboboxes must come back read-only, not free-text editable
        assert all(str(c["state"]) == "readonly" for c in combos)

    def test_reset_form(self, gui):
        fill_form(gui, min_age="20", max_age="30", years="9")
        gui.gender_var.set("female")
        gui.reset_form()
        assert gui.event_url_entry.get() == ""
        assert (gui.min_age_entry.get(), gui.max_age_entry.get(), gui.years_back_entry.get()) == \
               ("40", "49", "5")
        assert gui.gender_var.get() == "male"


@pytest.mark.gui
class TestValidation:
    @pytest.mark.parametrize("overrides, message", [
        ({"url": ""}, "Please enter an event URL."),
        ({"race": ""}, "Please enter a race name."),
        ({"min_age": "forty"}, "Ages and years back must be whole numbers."),
        ({"years": ""}, "Ages and years back must be whole numbers."),
        ({"min_age": "50", "max_age": "40"}, "Min age cannot be greater than max age."),
    ])
    def test_rejects_bad_input(self, gui, overrides, message):
        fill_form(gui, **overrides)
        gui.run_analysis()
        assert errors(gui) == [message]
        assert gui.is_running is False
        assert g.best_race_results_per_participant.instances == []   # no run started


@pytest.mark.gui
class TestRunAnalysis:
    def test_successful_run(self, gui, best_results_df):
        fill_form(gui)
        gui.run_analysis()
        gui.pump()

        assert errors(gui) == []
        assert gui.is_running is False
        assert gui.current_page == "results"

        rows = [gui.tree.item(i) for i in gui.tree.get_children()]
        assert len(rows) == 4
        assert [r["values"][0] for r in rows] == [1, 2, 3, 4]
        assert rows[0]["values"][1] == "דני"
        assert rows[0]["values"][4] == "2026-02-20"          # date trimmed
        assert rows[0]["values"][5] == "35:10"
        assert [r["tags"][0] for r in rows] == ["gold", "silver", "bronze", "even"]

        avg = g.format_seconds(best_results_df["תוצאה מיטבית_שניות"].mean())
        assert gui.stat_values["runners"]["text"] == "4"
        assert gui.stat_values["fastest"]["text"] == "35:10"
        assert gui.stat_values["average"]["text"] == avg
        assert gui.stat_values["third"]["text"] == "37:44"
        assert gui.results_title["text"] == "Top results — לוד"
        assert "Best 10K" in gui.results_subtitle["text"]
        assert "Men 40–49" in gui.results_subtitle["text"]
        assert gui.results_empty.winfo_manager() == ""

        assert str(gui.download_button["state"]) == "normal"
        assert str(gui.run_button["state"]) == "normal"
        assert gui.state_badge["text"] == "Done"
        assert gui.nav_items["results"][1]["text"] == "Results  4"

    def test_passes_parameters_to_engine(self, gui):
        fill_form(gui, min_age="30", max_age="39", years="3")
        gui.gender_var.set("female")
        gui.race_keyword_var.set("21")
        gui.category_var.set("21K")
        gui.run_analysis()
        gui.pump()

        run = g.best_race_results_per_participant.instances[-1]
        assert run.url == "https://regi.3plus.co.il/events/page/17381"
        assert run.race_name == "לוד"
        assert run.years_back == 3
        assert run.excel_path is True
        assert run.filter_kwargs == {
            "min_year": CURRENT_YEAR - 39, "max_year": CURRENT_YEAR - 30,
            "gender": "female", "race_keyword": "21",
        }
        assert run.category == "21K"

    def test_saves_history_and_refreshes_table(self, gui):
        fill_form(gui)
        gui.run_analysis()
        gui.pump()

        history = read_history()
        assert len(history) == 1
        assert history[0]["race_name"] == "לוד"
        assert history[0]["age_range"] == "40-49"
        assert os.path.exists(history[0]["file"])
        assert gui.history_tree.get_children() == (history[0]["id"],)
        assert gui.current_excel_file == history[0]["file"]

    def test_no_results(self, gui, monkeypatch, fake_analyzer_factory):
        monkeypatch.setattr(g, "best_race_results_per_participant", fake_analyzer_factory(results=None))
        fill_form(gui)
        gui.run_analysis()
        gui.pump()

        assert errors(gui) == ["No results found for the selected filters."]
        assert gui.state_badge["text"] == "Failed"
        assert gui.is_running is False
        assert str(gui.run_button["state"]) == "normal"
        assert not os.path.exists(g.HISTORY_FILE)

    def test_engine_exception_is_shown(self, gui, monkeypatch, fake_analyzer_factory):
        monkeypatch.setattr(g, "best_race_results_per_participant",
                            fake_analyzer_factory(raise_on="scrape"))
        fill_form(gui)
        gui.run_analysis()
        gui.pump()

        assert errors(gui) == ["Unknown event URL"]
        assert gui.status_label["text"] == "Analysis failed"
        assert str(gui.event_url_entry["state"]) == "normal"

    def test_ignored_while_running(self, gui):
        gui.is_running = True
        fill_form(gui)
        gui.run_analysis()
        assert g.best_race_results_per_participant.instances == []

    def test_new_analysis_clears_results(self, gui):
        fill_form(gui)
        gui.run_analysis()
        gui.pump()
        gui.new_analysis()

        assert gui.tree.get_children() == ()
        assert gui.stat_values["fastest"]["text"] == "—"
        assert gui.results_title["text"] == "Results"
        assert str(gui.download_button["state"]) == "disabled"
        assert gui.current_page == "analysis"
        assert gui.event_url_entry.get() == ""

    def test_download_copies_file(self, gui, monkeypatch, isolated_cwd):
        fill_form(gui)
        gui.run_analysis()
        gui.pump()
        target = isolated_cwd / "saved.xlsx"
        monkeypatch.setattr(g.filedialog, "asksaveasfilename", Recorder(str(target)))

        gui.download_excel()

        assert target.exists()
        assert len(gui.dialogs["showinfo"].calls) == 1


@pytest.mark.gui
class TestProgressDisplay:
    @pytest.mark.parametrize("raw, name, time, color", [
        ("דני כהן - 35:10", "דני כהן", "35:10", "success"),
        ("דני כהן - No results", "דני כהן", "No results", "danger"),
        ("דני כהן - Error", "דני כהן", "Error", "danger"),
        ("Scraping participants...", "Scraping participants...", "", None),
    ])
    def test_participant_line(self, gui, raw, name, time, color):
        gui.is_running = True
        gui.current_name, gui.current_step = raw, 3
        gui._update_progress_ui()
        assert gui.current_participant_label["text"] == name
        assert gui.current_time_label["text"] == time
        if color:
            assert gui.current_time_label["fg"].lower() == g.C[color].lower()

    def test_ignored_when_not_running(self, gui):
        gui.current_name, gui.current_step = "דני כהן - 35:10", 3
        gui._update_progress_ui()
        assert gui.current_participant_label["text"] == "—"

    @pytest.mark.parametrize("step, expected_status", [
        (1, "Scraping participants"),
        (2, "Filtering runners"),
        (3, "Fetching each runner"),
    ])
    def test_phase_text(self, gui, step, expected_status):
        gui._set_phase(step)
        assert gui.status_detail["text"].startswith(expected_status)
        assert gui.status_label["text"] == gui.status_detail["text"]


@pytest.mark.gui
class TestHistoryTab:
    @pytest.fixture
    def with_history(self, gui):
        write_history([history_entry(id="run-1"),
                       history_entry(id="run-2", race_name="לוד", gender="male")])
        gui.load_history_data()
        return gui

    def test_rows_use_run_id_and_readable_columns(self, with_history):
        gui = with_history
        assert gui.history_tree.get_children() == ("run-1", "run-2")
        values = gui.history_tree.item("run-1", "values")
        assert [str(v) for v in values] == \
               ["2026-09-19 21:02:16", "מודיעין", "21K", "21K", "Female", "50-59", "3"]
        assert gui.nav_items["history"][1]["text"] == "History  2"
        assert gui.history_empty.winfo_manager() == ""

    def test_buttons_follow_selection(self, with_history):
        gui = with_history
        assert str(gui.history_rerun_btn["state"]) == "disabled"
        gui.history_tree.selection_set("run-2")
        gui.pump()
        for btn in (gui.history_download_btn, gui.history_rerun_btn,
                    gui.history_edit_btn, gui.history_delete_btn):
            assert str(btn["state"]) == "normal"
        assert gui.history_selection_label["text"] == "לוד"

    def test_rerun_edit_disabled_while_running(self, with_history):
        gui = with_history
        gui.is_running = True
        gui.history_tree.selection_set("run-1")
        gui.on_history_select(None)
        assert str(gui.history_rerun_btn["state"]) == "disabled"
        assert str(gui.history_edit_btn["state"]) == "disabled"
        assert str(gui.history_download_btn["state"]) == "normal"

    def test_edit_loads_form(self, with_history):
        gui = with_history
        gui.show_page("history")
        gui.history_tree.selection_set("run-1")
        gui.history_edit()

        assert gui.current_page == "analysis"
        assert gui.event_url_entry.get() == "https://regi.3plus.co.il/events/page/1"
        assert gui.race_name_entry.get() == "מודיעין"
        assert (gui.min_age_entry.get(), gui.max_age_entry.get()) == ("50", "59")
        assert (gui.gender_var.get(), gui.race_keyword_var.get(), gui.category_var.get()) == \
               ("female", "21", "21K")
        assert gui.years_back_entry.get() == "3"
        assert g.best_race_results_per_participant.instances == []   # did not run

    def test_rerun_runs_and_replaces_old_excel(self, with_history, isolated_cwd):
        gui = with_history
        os.makedirs("excel", exist_ok=True)
        old = "excel/old.xlsx"
        open(old, "w").close()

        gui.history_tree.selection_set("run-1")
        gui.history_rerun()
        gui.pump()

        assert not os.path.exists(old)
        run = g.best_race_results_per_participant.instances[-1]
        assert run.race_name == "מודיעין"
        assert run.category == "21K"
        assert gui.current_page == "results"

    def test_delete_after_confirm(self, with_history):
        gui = with_history
        gui.history_tree.selection_set("run-1")
        gui.history_delete()
        assert [h["id"] for h in read_history()] == ["run-2"]
        assert gui.history_tree.get_children() == ("run-2",)

    def test_delete_cancelled(self, with_history):
        gui = with_history
        gui.dialogs["askyesno"].return_value = False
        gui.history_tree.selection_set("run-1")
        gui.history_delete()
        assert len(read_history()) == 2

    def test_download_missing_file(self, with_history):
        gui = with_history
        gui.history_tree.selection_set("run-1")
        gui.history_download()
        assert errors(gui) == ["The Excel file for this run no longer exists."]

    def test_download_existing_file(self, with_history, monkeypatch, isolated_cwd):
        gui = with_history
        os.makedirs("excel", exist_ok=True)
        with open("excel/old.xlsx", "wb") as f:
            f.write(b"xlsx")
        target = isolated_cwd / "copy.xlsx"
        monkeypatch.setattr(g.filedialog, "asksaveasfilename", Recorder(str(target)))

        gui.history_tree.selection_set("run-1")
        gui.history_download()

        assert target.read_bytes() == b"xlsx"

    def test_duplicate_ids_do_not_crash(self, gui):
        write_history([history_entry(id="same"), history_entry(id="same")])
        gui.load_history_data()
        assert gui.history_tree.get_children() == ("same",)

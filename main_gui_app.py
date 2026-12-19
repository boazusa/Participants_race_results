#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
Project: Running Records Analysis
Module: GUI Application (Tkinter)
Description: Desktop GUI for fetching, filtering, and displaying best race results.
             Provides a user-friendly desktop interface as an alternative to the web app.
Author: Boaz Bilgory
Email: boazusa@hotmail.com
Organization: self
Created: 22/11/2026
Version: 1.1.0
Python Version: 3.8+
Dependencies:
    - tkinter (built-in)
    - pandas >= 1.3.0
    - openpyxl >= 3.0.0
License: [boazusa@hotmail.com]
===============================================================================
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import os
import sys
import json
import uuid
import shutil
from datetime import datetime
import pandas as pd
from backend.race_analyzer_new import best_race_results_per_participant

APP_VERSION = "1.1.0"
HISTORY_FILE = "run_history.json"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# =============================================================================
# History persistence (unchanged behaviour)
# =============================================================================

def save_history(entry):
    """Save analysis entry to history file"""
    history = []

    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except Exception:
                history = []

    entry["id"] = str(uuid.uuid4())

    history.insert(0, entry)

    MAX_HISTORY = 50
    history = history[:MAX_HISTORY]

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=4)


def load_history():
    """Load analysis history from file"""
    if not os.path.exists(HISTORY_FILE):
        return []

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        try:
            history = json.load(f)
        except Exception:
            return []

    # Ensure every entry has an ID
    changed = False
    for entry in history:
        if "id" not in entry:
            entry["id"] = str(uuid.uuid4())
            changed = True

    if changed:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=4)

    return history


def delete_history(row_id):
    """Delete a history entry by ID"""
    history = load_history()
    history = [h for h in history if str(h.get("id")) != str(row_id)]

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=4)


# =============================================================================
# Formatting helpers
# =============================================================================

def format_date_only(date_str):
    """Format datetime string to show only date (YYYY-MM-DD)"""
    try:
        if pd.isna(date_str) or date_str == "":
            return ""
        if isinstance(date_str, str):
            dt = pd.to_datetime(date_str)
            return dt.strftime('%Y-%m-%d')
        elif hasattr(date_str, 'strftime'):
            return date_str.strftime('%Y-%m-%d')
        return str(date_str)
    except Exception:
        return str(date_str)


def format_seconds(value):
    """Seconds -> MM:SS or HH:MM:SS"""
    if value is None or pd.isna(value):
        return "—"
    seconds = float(value)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def format_elapsed(seconds):
    m, s = divmod(seconds, 60)
    return f"{int(m):02d}:{s:04.1f}"


# =============================================================================
# Design tokens (kept in step with static/css/app.css of the web app)
# =============================================================================

C = {
    "bg": "#F4F6FA",
    "surface": "#FFFFFF",
    "surface2": "#F8FAFC",
    "border": "#E3E8EF",
    "border_strong": "#CBD5E1",
    "text": "#0F172A",
    "muted": "#64748B",
    "subtle": "#94A3B8",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_pressed": "#1E40AF",
    "primary_soft": "#EFF4FF",
    "selection": "#DBEAFE",
    "success": "#15803D",
    "success_soft": "#ECFDF3",
    "danger": "#DC2626",
    "danger_soft": "#FEF2F2",
    "warning": "#B45309",
    "header": "#0F172A",
    "header_text": "#F8FAFC",
    "header_muted": "#94A3B8",
    "header_hover": "#1E293B",
    "gold": "#FFF6DD",
    "silver": "#F1F5F9",
    "bronze": "#FBEFE6",
    "stripe": "#FAFBFD",
    "disabled_bg": "#E2E8F0",
    "disabled_fg": "#94A3B8",
}

FONT = "Segoe UI"


class RaceAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.scale = max(1.0, root.winfo_fpixels('1i') / 96.0)

        self.root.title("Race Analyzer")
        w, h = self.px(1180), self.px(840)
        self.root.geometry(f"{w}x{h}")
        self.root.minsize(self.px(980), self.px(680))
        self.root.configure(bg=C["bg"])
        self._center_window(w, h)
        self._set_window_icon()

        self.fonts = {
            "title": (FONT, 15, "bold"),
            "h1": (FONT, 16, "bold"),
            "h2": (FONT, 12, "bold"),
            "body": (FONT, 10),
            "body_bold": (FONT, 10, "bold"),
            "small": (FONT, 9),
            "small_bold": (FONT, 9, "bold"),
            "overline": (FONT, 8, "bold"),
            "stat": (FONT, 18, "bold"),
            "nav": (FONT, 10, "bold"),
        }

        self.setup_styles()

        # State
        self.current_name = ""
        self.current_step = 0
        self.is_running = False
        self.analysis_start_time = None
        self.loading_timer = None
        self.current_excel_file = None
        self.last_run = None
        self.form_widgets = []

        # Layout
        self.create_header()
        self.create_footer()
        self.create_pages()
        self.show_page("analysis")

    # ------------------------------------------------------------------ utils

    def px(self, n):
        """Scale a pixel value for the current display DPI."""
        return int(round(n * self.scale))

    def _center_window(self, w, h):
        self.root.update_idletasks()
        x = max(0, (self.root.winfo_screenwidth() - w) // 2)
        y = max(0, (self.root.winfo_screenheight() - h) // 3)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _set_window_icon(self):
        ico = os.path.join(BASE_DIR, "icon", "app_icon.ico")
        try:
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except tk.TclError:
            pass

    def _load_logo(self, size):
        """Crop the navy interior of the app icon and shrink it for the header."""
        path = os.path.join(BASE_DIR, "icon", "running_icon_1.png")
        try:
            full = tk.PhotoImage(file=path)
            x1, y1, x2, y2 = 170, 250, 1030, 1110  # navy-only square around the runner
            factor = max(1, (x2 - x1) // size)
            logo = tk.PhotoImage()
            logo.tk.call(logo, "copy", full, "-from", x1, y1, x2, y2, "-subsample", factor, factor)
            return logo
        except tk.TclError:
            return None

    # ----------------------------------------------------------------- styles

    def setup_styles(self):
        """Configure ttk styles for a flat, modern look"""
        style = ttk.Style()
        style.theme_use('clam')
        f = lambda key: getattr(self, "fonts")[key]

        def flat_button(name, bg, fg, hover, pressed, border=None, font=f("body_bold"), padding=(16, 8)):
            border = border or bg
            style.configure(name, background=bg, foreground=fg, bordercolor=border, borderwidth=1,
                            lightcolor=bg, darkcolor=bg, focuscolor=bg, focusthickness=0,
                            relief='solid', font=font, padding=(self.px(padding[0]), self.px(padding[1])))
            style.map(name,
                      background=[('disabled', C["disabled_bg"]), ('pressed', pressed), ('active', hover)],
                      foreground=[('disabled', C["disabled_fg"])],
                      bordercolor=[('disabled', C["disabled_bg"]), ('active', border if border != bg else hover)],
                      lightcolor=[('disabled', C["disabled_bg"]), ('pressed', pressed), ('active', hover)],
                      darkcolor=[('disabled', C["disabled_bg"]), ('pressed', pressed), ('active', hover)])

        flat_button('Primary.TButton', C["primary"], "white", C["primary_hover"], C["primary_pressed"])
        flat_button('Secondary.TButton', C["surface"], C["text"], C["surface2"], C["border"],
                    border=C["border_strong"])
        flat_button('Danger.TButton', C["surface"], C["danger"], C["danger_soft"], "#FEE2E2",
                    border="#FCA5A5")
        flat_button('Chip.TButton', C["surface"], C["text"], C["primary_soft"], C["selection"],
                    border=C["border_strong"], font=f("small"), padding=(12, 3))
        flat_button('ChipActive.TButton', C["primary_soft"], C["primary"], C["selection"], C["selection"],
                    border=C["primary"], font=f("small_bold"), padding=(12, 3))
        flat_button('Seg.TButton', C["surface2"], C["muted"], C["border"], C["border"],
                    border=C["border_strong"], font=f("body"), padding=(10, 6))
        flat_button('SegActive.TButton', C["surface"], C["text"], C["surface"], C["surface"],
                    border=C["primary"], font=f("body_bold"), padding=(10, 6))

        # Combobox
        style.configure('TCombobox', fieldbackground=C["surface"], background=C["surface"],
                        foreground=C["text"], bordercolor=C["border_strong"], lightcolor=C["surface"],
                        darkcolor=C["surface"], arrowcolor=C["muted"], arrowsize=self.px(12),
                        padding=(self.px(8), self.px(6)), selectbackground=C["surface"],
                        selectforeground=C["text"])
        style.map('TCombobox',
                  fieldbackground=[('readonly', C["surface"]), ('disabled', C["surface2"])],
                  foreground=[('disabled', C["disabled_fg"])],
                  bordercolor=[('focus', C["primary"]), ('hover', C["muted"])],
                  selectbackground=[('readonly', C["surface"])],
                  selectforeground=[('readonly', C["text"])])
        self.root.option_add('*TCombobox*Listbox.font', f("body"))
        self.root.option_add('*TCombobox*Listbox.selectBackground', C["primary"])
        self.root.option_add('*TCombobox*Listbox.selectForeground', "white")

        # Treeview
        style.configure('Treeview', background=C["surface"], fieldbackground=C["surface"],
                        foreground=C["text"], rowheight=self.px(34), font=f("body"),
                        bordercolor=C["border"], borderwidth=0, relief='flat')
        style.map('Treeview',
                  background=[('selected', C["selection"])],
                  foreground=[('selected', C["text"])])
        style.configure('Treeview.Heading', background=C["surface2"], foreground=C["muted"],
                        font=f("small_bold"), relief='flat', borderwidth=0,
                        bordercolor=C["border"], lightcolor=C["surface2"], darkcolor=C["border"],
                        padding=(self.px(10), self.px(8)))
        style.map('Treeview.Heading', background=[('active', C["border"])])
        style.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])  # no outer border

        # Scrollbar
        style.configure('Vertical.TScrollbar', background=C["border"], troughcolor=C["surface"],
                        bordercolor=C["surface"], lightcolor=C["border"], darkcolor=C["border"],
                        arrowcolor=C["muted"], gripcount=0)
        style.map('Vertical.TScrollbar', background=[('active', C["border_strong"])])

        # Progress bar
        style.configure('Thin.Horizontal.TProgressbar', thickness=self.px(5),
                        troughcolor=C["primary_soft"], background=C["primary"],
                        bordercolor=C["primary_soft"], lightcolor=C["primary"], darkcolor=C["primary"])

    # ----------------------------------------------------- building blocks

    def card(self, parent):
        """White panel with a 1px border."""
        return tk.Frame(parent, bg=C["surface"], highlightthickness=1,
                        highlightbackground=C["border"], highlightcolor=C["border"])

    def label(self, parent, text="", font="body", fg=None, bg=None, **kw):
        return tk.Label(parent, text=text, font=self.fonts[font], fg=fg or C["text"],
                        bg=bg or parent["bg"], **kw)

    def entry(self, parent, width=None):
        """Entry with inner padding and a focus ring (wrapper frame draws the border)."""
        wrapper = tk.Frame(parent, bg=C["surface"], highlightthickness=1,
                           highlightbackground=C["border_strong"], highlightcolor=C["border_strong"])
        e = tk.Entry(wrapper, font=self.fonts["body"], bg=C["surface"], fg=C["text"],
                     insertbackground=C["text"], relief='flat', bd=0, highlightthickness=0,
                     disabledbackground=C["surface2"], disabledforeground=C["disabled_fg"])
        e.pack(fill='x', padx=self.px(10), pady=self.px(7))
        if width:
            e.configure(width=width)
        e.wrapper = wrapper

        def ring(color):
            wrapper.configure(highlightbackground=color, highlightcolor=color)

        e.bind("<FocusIn>", lambda ev: ring(C["primary"]), add='+')
        e.bind("<FocusOut>", lambda ev: ring(C["border_strong"]), add='+')
        wrapper.bind("<Button-1>", lambda ev: e.focus_set())
        self.add_context_menu(e)
        self.form_widgets.append(e)
        return e

    def field(self, parent, row, col, text, widget_factory, colspan=1, hint=None):
        """Label above a widget, laid out in a grid cell."""
        cell = tk.Frame(parent, bg=parent["bg"])
        cell.grid(row=row, column=col, columnspan=colspan, sticky='new',
                  padx=(0 if col == 0 else self.px(10), 0 if col + colspan >= 2 else self.px(10)),
                  pady=(0, self.px(10)))
        self.label(cell, text, font="small_bold").pack(anchor='w', pady=(0, self.px(3)))
        widget = widget_factory(cell)
        getattr(widget, "wrapper", widget).pack(fill='x')
        if hint:
            self.label(cell, hint, font="small", fg=C["muted"]).pack(anchor='w', pady=(self.px(2), 0))
        return widget

    def section_title(self, parent, text, row, first=False):
        frame = tk.Frame(parent, bg=parent["bg"])
        frame.grid(row=row, column=0, columnspan=2, sticky='ew',
                   pady=(0 if first else self.px(2), self.px(8)))
        if not first:
            tk.Frame(frame, bg=C["border"], height=1).pack(fill='x', pady=(0, self.px(10)))
        self.label(frame, text.upper(), font="overline", fg=C["muted"]).pack(anchor='w')

    def combobox(self, parent, var, values):
        cb = ttk.Combobox(parent, textvariable=var, values=values, state='readonly',
                          font=self.fonts["body"])
        self.form_widgets.append(cb)
        return cb

    # ----------------------------------------------------------------- header

    def create_header(self):
        header = tk.Frame(self.root, bg=C["header"], height=self.px(64))
        header.pack(fill='x', side='top')
        header.pack_propagate(False)

        brand = tk.Frame(header, bg=C["header"])
        brand.pack(side='left', padx=(self.px(24), 0))

        self.logo_img = self._load_logo(self.px(36))
        if self.logo_img:
            tk.Label(brand, image=self.logo_img, bg=C["header"]).pack(side='left', padx=(0, self.px(12)))

        text_box = tk.Frame(brand, bg=C["header"])
        text_box.pack(side='left')
        tk.Label(text_box, text="Race Analyzer", font=self.fonts["title"],
                 bg=C["header"], fg=C["header_text"]).pack(anchor='w')
        tk.Label(text_box, text="Best race results by age group", font=self.fonts["small"],
                 bg=C["header"], fg=C["header_muted"]).pack(anchor='w')

        # Navigation tabs
        nav = tk.Frame(header, bg=C["header"])
        nav.pack(side='right', fill='y', padx=(0, self.px(16)))
        self.nav_items = {}
        for key, text in (("analysis", "New analysis"), ("results", "Results"), ("history", "History")):
            item = tk.Frame(nav, bg=C["header"], cursor='hand2')
            item.pack(side='left', fill='y', padx=self.px(2))
            lbl = tk.Label(item, text=text, font=self.fonts["nav"], bg=C["header"],
                           fg=C["header_muted"], padx=self.px(14), cursor='hand2')
            lbl.pack(fill='both', expand=True)
            bar = tk.Frame(item, bg=C["header"], height=self.px(3))
            bar.pack(fill='x', side='bottom')
            for w in (item, lbl):
                w.bind("<Button-1>", lambda e, k=key: self.show_page(k))
                w.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
                w.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))
            self.nav_items[key] = (item, lbl, bar)

    def _nav_hover(self, key, on):
        if key == getattr(self, "current_page", None):
            return
        _, lbl, _ = self.nav_items[key]
        lbl.configure(fg=C["header_text"] if on else C["header_muted"])

    def set_nav_badge(self, key, count):
        base = {"results": "Results", "history": "History"}[key]
        _, lbl, _ = self.nav_items[key]
        lbl.configure(text=f"{base}  {count}" if count else base)

    def show_page(self, key):
        self.current_page = key
        self.pages[key].tkraise()
        for k, (_, lbl, bar) in self.nav_items.items():
            active = k == key
            lbl.configure(fg=C["header_text"] if active else C["header_muted"])
            bar.configure(bg=C["primary"] if active else C["header"])

    # ----------------------------------------------------------------- footer

    def create_footer(self):
        footer = tk.Frame(self.root, bg=C["surface"], height=self.px(30))
        footer.pack(fill='x', side='bottom')
        footer.pack_propagate(False)
        tk.Frame(self.root, bg=C["border"], height=1).pack(fill='x', side='bottom')  # top border

        self.status_dot = tk.Label(footer, text="●", font=self.fonts["small"],
                                   bg=C["surface"], fg=C["success"])
        self.status_dot.pack(side='left', padx=(self.px(20), self.px(4)))
        self.status_label = tk.Label(footer, text="Ready", font=self.fonts["small"],
                                     bg=C["surface"], fg=C["muted"])
        self.status_label.pack(side='left')

        tk.Label(footer, text=f"Built by Boaz Bilgory  ·  Version {APP_VERSION}",
                 font=self.fonts["small"], bg=C["surface"], fg=C["subtle"]).pack(side='right',
                                                                                 padx=self.px(20))

    def set_status(self, text, kind="ok"):
        colors = {"ok": C["success"], "busy": C["primary"], "error": C["danger"], "idle": C["subtle"]}
        self.status_label.configure(text=text)
        self.status_dot.configure(fg=colors.get(kind, C["subtle"]))

    # ------------------------------------------------------------------ pages

    def create_pages(self):
        container = tk.Frame(self.root, bg=C["bg"])
        container.pack(fill='both', expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.pages = {}
        for key in ("analysis", "results", "history"):
            page = tk.Frame(container, bg=C["bg"], padx=self.px(24), pady=self.px(20))
            page.grid(row=0, column=0, sticky='nsew')
            self.pages[key] = page

        self.create_analysis_page(self.pages["analysis"])
        self.create_results_section(self.pages["results"])
        self.create_history_section(self.pages["history"])

    def page_header(self, parent, title, subtitle):
        head = tk.Frame(parent, bg=C["bg"])
        head.pack(fill='x', pady=(0, self.px(16)))
        left = tk.Frame(head, bg=C["bg"])
        left.pack(side='left', fill='x', expand=True)
        title_lbl = self.label(left, title, font="h1")
        title_lbl.pack(anchor='w')
        sub_lbl = self.label(left, subtitle, font="body", fg=C["muted"])
        sub_lbl.pack(anchor='w', pady=(self.px(2), 0))
        right = tk.Frame(head, bg=C["bg"])
        right.pack(side='right')
        return title_lbl, sub_lbl, right

    # ----------------------------------------------------------- analysis page

    def create_analysis_page(self, page):
        self.page_header(page, "New analysis",
                         "Pick an event and an age group to rank participants by their best "
                         "result in recent years.")

        body = tk.Frame(page, bg=C["bg"])
        body.pack(fill='both', expand=True)
        body.grid_columnconfigure(0, weight=3, uniform='cols')
        body.grid_columnconfigure(1, weight=2, uniform='cols')
        body.grid_rowconfigure(0, weight=1)

        form_card = self.card(body)
        form_card.grid(row=0, column=0, sticky='nsew', padx=(0, self.px(16)))
        self.create_input_fields(form_card)

        status_card = self.card(body)
        status_card.grid(row=0, column=1, sticky='nsew')
        self.create_progress_section(status_card)

    def create_input_fields(self, parent):
        """Create input field sections"""
        # Action bar is pinned to the bottom of the card so it is always visible
        actions = tk.Frame(parent, bg=C["surface2"], padx=self.px(24), pady=self.px(12))
        actions.pack(side='bottom', fill='x')
        tk.Frame(parent, bg=C["border"], height=1).pack(side='bottom', fill='x')

        self.run_button = ttk.Button(actions, text="▶  Run analysis", style='Primary.TButton',
                                     cursor='hand2', command=self.run_analysis)
        self.run_button.pack(side='right')
        self.reset_button = ttk.Button(actions, text="Reset", style='Secondary.TButton',
                                       cursor='hand2', command=self.reset_form)
        self.reset_button.pack(side='right', padx=(0, self.px(8)))
        self.form_widgets.append(self.reset_button)
        self.label(actions, "Enter ↵ to run", font="small", fg=C["subtle"]).pack(side='left')

        # Create scrollable canvas for the form
        canvas = tk.Canvas(parent, bg=C["surface"], highlightthickness=0)
        canvas.pack(side='left', fill='both', expand=True)

        scrollbar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        scrollbar.pack(side='right', fill='y')
        canvas.configure(yscrollcommand=scrollbar.set)

        inner = tk.Frame(canvas, bg=C["surface"], padx=self.px(24), pady=self.px(16))
        canvas_window = canvas.create_window((0, 0), window=inner, anchor='nw')

        # Update scrollregion when inner frame changes size
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfig(canvas_window, width=e.width))

        # Mouse wheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all('<MouseWheel>', _on_mousewheel)

        inner.grid_columnconfigure(0, weight=1, uniform='f')
        inner.grid_columnconfigure(1, weight=1, uniform='f')

        # --- Event
        self.section_title(inner, "Event", 0, first=True)
        self.event_url_entry = self.field(inner, 1, 0, "Event URL", self.entry, colspan=2)
        self.race_name_entry = self.field(inner, 2, 0, "Race name  (used in the Excel file name)",
                                          self.entry, colspan=2)

        # --- Participants
        self.section_title(inner, "Participants", 3)
        self.min_age_entry = self.field(inner, 4, 0, "Min age", self.entry)
        self.max_age_entry = self.field(inner, 4, 1, "Max age", self.entry)
        self.min_age_entry.insert(0, '40')
        self.max_age_entry.insert(0, '49')

        presets_row = tk.Frame(inner, bg=C["surface"])
        presets_row.grid(row=5, column=0, columnspan=2, sticky='w', pady=(0, self.px(14)))
        self.label(presets_row, "Presets", font="small", fg=C["muted"]).pack(side='left', padx=(0, self.px(8)))
        self.preset_buttons = []
        # 18-59 is a common range for many races
        for text, min_a, max_a in [('30–39', 30, 39), ('40–49', 40, 49), ('50–59', 50, 59), ('18–59', 18, 59)]:
            btn = ttk.Button(presets_row, text=text, style='Chip.TButton', cursor='hand2',
                             command=lambda ma=min_a, xa=max_a: self.set_age_range(ma, xa))
            btn.pack(side='left', padx=(0, self.px(6)))
            self.preset_buttons.append((btn, str(min_a), str(max_a)))
            self.form_widgets.append(btn)
        for e in (self.min_age_entry, self.max_age_entry):
            e.bind("<KeyRelease>", lambda ev: self._sync_presets(), add='+')
        self._sync_presets()

        # Gender segmented control
        self.gender_var = tk.StringVar(value='male')
        self.field(inner, 6, 0, "Gender", self._gender_control)
        self.gender_var.trace_add('write', lambda *a: self._sync_gender())

        self.race_keyword_var = tk.StringVar(value='10')
        self.field(inner, 6, 1, "Race distance",
                   lambda p: self.combobox(p, self.race_keyword_var, ['5', '10', '15', '21']),
                   hint="Race at this event to take participants from (km)")

        # --- Results
        self.section_title(inner, "Results", 7)
        self.category_var = tk.StringVar(value='10K')
        self.field(inner, 8, 0, "Best-result category",
                   lambda p: self.combobox(p, self.category_var, ['5K', '10K', '15K', '21K']),
                   hint="Distance used to compare best times")
        self.years_back_entry = self.field(inner, 8, 1, "Years back", self.entry,
                                           hint="Only count results from the last N years")
        self.years_back_entry.insert(0, '5')

        self.root.bind("<Return>", lambda e: self.run_analysis() if self.current_page == "analysis" else None)

    def _gender_control(self, parent):
        seg = tk.Frame(parent, bg=C["surface"])
        self.gender_buttons = {}
        for i, (value, text) in enumerate((("male", "Male"), ("female", "Female"))):
            b = ttk.Button(seg, text=text, cursor='hand2',
                           command=lambda v=value: self.gender_var.set(v))
            b.grid(row=0, column=i, sticky='ew')
            seg.grid_columnconfigure(i, weight=1, uniform='g')
            self.gender_buttons[value] = b
            self.form_widgets.append(b)
        self._sync_gender()
        return seg

    def _sync_gender(self):
        for value, b in self.gender_buttons.items():
            b.configure(style='SegActive.TButton' if self.gender_var.get() == value else 'Seg.TButton')

    def _sync_presets(self):
        lo, hi = self.min_age_entry.get().strip(), self.max_age_entry.get().strip()
        for btn, a, b in self.preset_buttons:
            btn.configure(style='ChipActive.TButton' if (lo, hi) == (a, b) else 'Chip.TButton')

    def create_progress_section(self, parent):
        """Run status panel: step tracker, timer and current participant"""
        inner = tk.Frame(parent, bg=C["surface"], padx=self.px(24), pady=self.px(20))
        inner.pack(fill='both', expand=True)

        top = tk.Frame(inner, bg=C["surface"])
        top.pack(fill='x')
        self.label(top, "RUN STATUS", font="overline", fg=C["muted"]).pack(side='left')
        self.state_badge = tk.Label(top, text="Idle", font=self.fonts["small_bold"],
                                    bg=C["surface2"], fg=C["muted"], padx=self.px(8), pady=self.px(1))
        self.state_badge.pack(side='right')

        # Elapsed timer
        timer_box = tk.Frame(inner, bg=C["surface"])
        timer_box.pack(fill='x', pady=(self.px(16), self.px(4)))
        self.overlay_time_label = self.label(timer_box, "00:00.0", font="stat")
        self.overlay_time_label.pack(anchor='w')
        self.status_detail = self.label(timer_box, "Fill in the form and click Run analysis.",
                                        font="small", fg=C["muted"], wraplength=self.px(330), justify='left')
        self.status_detail.pack(anchor='w')

        # Progress bar
        self.progress_bar = ttk.Progressbar(inner, style='Thin.Horizontal.TProgressbar',
                                            mode='determinate', value=0)
        self.progress_bar.pack(fill='x', pady=(self.px(14), self.px(18)))

        # Steps
        self.step_widgets = []
        steps = ["Scraping participants", "Filtering runners", "Fetching & ranking best results"]
        d = self.px(24)
        for i, text in enumerate(steps, start=1):
            row = tk.Frame(inner, bg=C["surface"])
            row.pack(fill='x', pady=self.px(5))
            cv = tk.Canvas(row, width=d, height=d, bg=C["surface"], highlightthickness=0)
            cv.pack(side='left')
            lbl = self.label(row, text, font="body", fg=C["muted"])
            lbl.pack(side='left', padx=(self.px(10), 0))
            self.step_widgets.append((cv, lbl, i))
        self.set_step(0)

        # Now processing
        now = tk.Frame(inner, bg=C["surface2"], highlightthickness=1, highlightbackground=C["border"],
                       padx=self.px(14), pady=self.px(10))
        now.pack(fill='x', pady=(self.px(18), 0))
        self.label(now, "NOW PROCESSING", font="overline", fg=C["muted"]).pack(anchor='w')
        row = tk.Frame(now, bg=C["surface2"])
        row.pack(fill='x', pady=(self.px(4), 0))
        self.current_participant_label = self.label(row, "—", font="body_bold")
        self.current_participant_label.pack(side='left')
        self.current_time_label = self.label(row, "", font="body_bold", fg=C["success"])
        self.current_time_label.pack(side='right')

    def set_step(self, current):
        """0 = idle, 1..3 = active step, 4 = all done"""
        d = self.px(24)
        r = d / 2 - self.px(2)
        cx = cy = d / 2
        for cv, lbl, i in self.step_widgets:
            cv.delete('all')
            if i < current:
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C["success"], outline=C["success"])
                cv.create_text(cx, cy, text="✓", fill="white", font=(FONT, 9, "bold"))
                lbl.configure(fg=C["text"], font=self.fonts["body"])
            elif i == current:
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C["primary_soft"],
                               outline=C["primary"], width=2)
                cv.create_text(cx, cy, text=str(i), fill=C["primary"], font=(FONT, 9, "bold"))
                lbl.configure(fg=C["text"], font=self.fonts["body_bold"])
            else:
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, outline=C["border_strong"], width=2)
                cv.create_text(cx, cy, text=str(i), fill=C["subtle"], font=(FONT, 9, "bold"))
                lbl.configure(fg=C["muted"], font=self.fonts["body"])

    def set_badge(self, text, kind):
        palette = {
            "idle": (C["surface2"], C["muted"]),
            "running": (C["primary_soft"], C["primary"]),
            "done": (C["success_soft"], C["success"]),
            "error": (C["danger_soft"], C["danger"]),
        }
        bg, fg = palette[kind]
        self.state_badge.configure(text=text, bg=bg, fg=fg)

    # ------------------------------------------------------------ results page

    def create_results_section(self, page):
        """Create results display section"""
        self.results_title, self.results_subtitle, actions = self.page_header(
            page, "Results", "Run an analysis to see the ranking here.")

        self.download_button = ttk.Button(actions, text="⤓  Download Excel", style='Primary.TButton',
                                          cursor='hand2', command=self.download_excel, state='disabled')
        self.download_button.pack(side='right')
        self.new_analysis_button = ttk.Button(actions, text="New analysis", style='Secondary.TButton',
                                              cursor='hand2', command=self.new_analysis, state='disabled')
        self.new_analysis_button.pack(side='right', padx=(0, self.px(8)))

        # Stat tiles
        tiles = tk.Frame(page, bg=C["bg"])
        tiles.pack(fill='x', pady=(0, self.px(16)))
        self.stat_values = {}
        for i, (key, label) in enumerate((("runners", "RUNNERS"), ("fastest", "FASTEST"),
                                          ("average", "AVERAGE"), ("third", "3RD PLACE"))):
            tiles.grid_columnconfigure(i, weight=1, uniform='t')
            tile = self.card(tiles)
            tile.grid(row=0, column=i, sticky='ew', padx=(0 if i == 0 else self.px(12), 0))
            box = tk.Frame(tile, bg=C["surface"], padx=self.px(18), pady=self.px(12))
            box.pack(fill='both')
            self.label(box, label, font="overline", fg=C["muted"]).pack(anchor='w')
            val = self.label(box, "—", font="stat",
                             fg=C["primary"] if key == "fastest" else C["text"])
            val.pack(anchor='w', pady=(self.px(2), 0))
            self.stat_values[key] = val

        # Table
        table_card = self.card(page)
        table_card.pack(fill='both', expand=True)
        table_frame = tk.Frame(table_card, bg=C["surface"])
        table_frame.pack(fill='both', expand=True)

        columns = ('rank', 'first_name', 'last_name', 'event_name', 'date', 'result', 'pace')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', selectmode='browse')
        spec = [
            ('rank', '#', 56, 'center', False),
            ('first_name', 'FIRST NAME', 130, 'w', True),
            ('last_name', 'LAST NAME', 130, 'w', True),
            ('event_name', 'EVENT', 300, 'w', True),
            ('date', 'DATE', 110, 'center', False),
            ('result', 'RESULT', 100, 'center', False),
            ('pace', 'PACE /KM', 100, 'center', False),
        ]
        for col, text, width, anchor, stretch in spec:
            self.tree.heading(col, text=text, anchor=anchor)
            self.tree.column(col, width=self.px(width), minwidth=self.px(40), anchor=anchor, stretch=stretch)

        self.tree.tag_configure('odd', background=C["surface"])
        self.tree.tag_configure('even', background=C["stripe"])
        self.tree.tag_configure('gold', background=C["gold"], font=self.fonts["body_bold"])
        self.tree.tag_configure('silver', background=C["silver"], font=self.fonts["body_bold"])
        self.tree.tag_configure('bronze', background=C["bronze"], font=self.fonts["body_bold"])

        scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        self.results_empty = self._empty_state(
            table_frame, "No results yet",
            "Results appear here after you run an analysis.")
        self._toggle_empty(self.tree, self.results_empty)

    def _empty_state(self, parent, title, text):
        box = tk.Frame(parent, bg=C["surface"])
        self.label(box, title, font="h2").pack()
        self.label(box, text, font="body", fg=C["muted"]).pack(pady=(self.px(4), 0))
        return box

    def _toggle_empty(self, tree, empty_widget):
        if tree.get_children():
            empty_widget.place_forget()
        else:
            empty_widget.place(relx=0.5, rely=0.45, anchor='center')

    # ------------------------------------------------------------ history page

    def create_history_section(self, page):
        """Create history section with previous runs"""
        _, _, actions = self.page_header(page, "History", "Download, rerun or edit previous analyses. "
                                                          "Double-click a row to load it into the form.")
        refresh_btn = ttk.Button(actions, text="↻  Refresh", style='Secondary.TButton',
                                 cursor='hand2', command=self.refresh_history)
        refresh_btn.pack(side='right')

        card = self.card(page)
        card.pack(fill='both', expand=True)

        # Toolbar
        toolbar = tk.Frame(card, bg=C["surface"], padx=self.px(16), pady=self.px(12))
        toolbar.pack(fill='x')
        # Separate labels: mixing English + Hebrew in one Tk label garbles the order
        self.history_selection_label = self.label(toolbar, "Select a run", font="body_bold", fg=C["muted"])
        self.history_selection_label.pack(side='left')
        self.history_selection_date = self.label(toolbar, "", font="small", fg=C["muted"])
        self.history_selection_date.pack(side='left', padx=(self.px(10), 0))

        self.history_delete_btn = ttk.Button(toolbar, text="Delete", style='Danger.TButton',
                                             cursor='hand2', command=self.history_delete, state='disabled')
        self.history_delete_btn.pack(side='right')
        self.history_edit_btn = ttk.Button(toolbar, text="Edit & rerun", style='Secondary.TButton',
                                           cursor='hand2', command=self.history_edit, state='disabled')
        self.history_edit_btn.pack(side='right', padx=(0, self.px(8)))
        self.history_rerun_btn = ttk.Button(toolbar, text="Rerun", style='Secondary.TButton',
                                            cursor='hand2', command=self.history_rerun, state='disabled')
        self.history_rerun_btn.pack(side='right', padx=(0, self.px(8)))
        self.history_download_btn = ttk.Button(toolbar, text="⤓  Download", style='Primary.TButton',
                                               cursor='hand2', command=self.history_download, state='disabled')
        self.history_download_btn.pack(side='right', padx=(0, self.px(8)))

        tk.Frame(card, bg=C["border"], height=1).pack(fill='x')

        table_frame = tk.Frame(card, bg=C["surface"])
        table_frame.pack(fill='both', expand=True)

        columns = ('timestamp', 'race_name', 'distance', 'category', 'gender', 'age_range', 'years')
        self.history_tree = ttk.Treeview(table_frame, columns=columns, show='headings', selectmode='browse')
        spec = [
            ('timestamp', 'DATE', 170, 'w', False),
            ('race_name', 'RACE', 260, 'w', True),
            ('distance', 'DISTANCE', 90, 'center', False),
            ('category', 'CATEGORY', 100, 'center', False),
            ('gender', 'GENDER', 90, 'center', False),
            ('age_range', 'AGE GROUP', 100, 'center', False),
            ('years', 'YEARS BACK', 100, 'center', False),
        ]
        for col, text, width, anchor, stretch in spec:
            self.history_tree.heading(col, text=text, anchor=anchor)
            self.history_tree.column(col, width=self.px(width), minwidth=self.px(40),
                                     anchor=anchor, stretch=stretch)
        self.history_tree.tag_configure('odd', background=C["surface"])
        self.history_tree.tag_configure('even', background=C["stripe"])

        history_scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=history_scrollbar.set)
        self.history_tree.pack(side='left', fill='both', expand=True)
        history_scrollbar.pack(side='right', fill='y')

        self.history_empty = self._empty_state(table_frame, "No history yet",
                                               "Every analysis you run is saved here.")

        self.history_tree.bind('<<TreeviewSelect>>', self.on_history_select)
        self.history_tree.bind('<Double-1>', lambda e: self.history_edit() if self.history_tree.identify_row(e.y) else None)
        self.history_tree.bind('<Delete>', lambda e: self.history_delete())

        self.load_history_data()

    def refresh_history(self):
        """Refresh history data"""
        self.load_history_data()

    def load_history_data(self):
        """Load and display history data"""
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        history = load_history()

        for i, run in enumerate(history):
            run_id = str(run.get('id', ''))
            if not run_id or self.history_tree.exists(run_id):
                continue
            gender = run.get('gender', '')
            self.history_tree.insert('', 'end', iid=run_id, tags=('even' if i % 2 else 'odd',), values=(
                run.get('timestamp', ''),
                run.get('race_name', ''),
                f"{run.get('race_keyword', '')}K",
                run.get('category', ''),
                gender.capitalize() if gender else '',
                run.get('age_range', ''),
                run.get('years_back', ''),
            ))

        self.set_nav_badge("history", len(self.history_tree.get_children()))
        self._toggle_empty(self.history_tree, self.history_empty)
        self.on_history_select(None)

    def _selected_run(self):
        """Return the history entry for the selected row, or None"""
        selection = self.history_tree.selection()
        if not selection:
            return None
        run_id = selection[0]
        for run in load_history():
            if str(run.get('id')) == run_id:
                return run
        return None

    def on_history_select(self, event):
        """Handle history row selection"""
        selection = self.history_tree.selection()
        has = bool(selection)
        for btn in (self.history_download_btn, self.history_delete_btn):
            btn.config(state='normal' if has else 'disabled')
        for btn in (self.history_rerun_btn, self.history_edit_btn):
            btn.config(state='normal' if has and not self.is_running else 'disabled')
        if has:
            values = self.history_tree.item(selection[0], 'values')
            self.history_selection_label.config(text=values[1], fg=C["text"])
            self.history_selection_date.config(text=values[0])
        else:
            self.history_selection_label.config(text="Select a run", fg=C["muted"])
            self.history_selection_date.config(text="")

    def history_download(self):
        """Download Excel file from selected history entry"""
        run = self._selected_run()
        if not run:
            return
        file_path = run.get('file')
        if file_path and os.path.exists(file_path):
            save_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=os.path.basename(file_path),
                filetypes=[("Excel files", "*.xlsx")]
            )
            if save_path:
                shutil.copy(file_path, save_path)
                self.set_status(f"Saved {os.path.basename(save_path)}")
                messagebox.showinfo("Saved", f"File saved to:\n{save_path}")
        else:
            messagebox.showerror("File not found", "The Excel file for this run no longer exists.")

    def _populate_form(self, run):
        self._set_entry(self.event_url_entry, run.get('event_url', ''))
        self._set_entry(self.race_name_entry, run.get('race_name', ''))
        self._set_entry(self.min_age_entry, run.get('min_age', ''))
        self._set_entry(self.max_age_entry, run.get('max_age', ''))
        self.gender_var.set(run.get('gender', 'male'))
        self.race_keyword_var.set(run.get('race_keyword', '10'))
        self.category_var.set(run.get('category', '10K'))
        self._set_entry(self.years_back_entry, run.get('years_back', '5'))
        self._sync_presets()

    @staticmethod
    def _set_entry(entry, value):
        entry.delete(0, tk.END)
        entry.insert(0, str(value))

    def history_rerun(self):
        """Rerun analysis from selected history entry"""
        if self.is_running:
            return
        run = self._selected_run()
        if not run:
            return
        self._populate_form(run)
        self.show_page("analysis")
        self.run_analysis(edit_id=run.get('id'))

    def history_edit(self):
        """Edit and rerun from selected history entry"""
        if self.is_running:
            return
        run = self._selected_run()
        if not run:
            return
        self._populate_form(run)
        self.show_page("analysis")
        self.set_status("Loaded a previous run. Adjust the parameters and click Run analysis.", "idle")
        self.event_url_entry.focus_set()

    def history_delete(self):
        """Delete selected history entry"""
        selection = self.history_tree.selection()
        if not selection:
            return
        if not messagebox.askyesno("Delete run", "Delete this history record?", icon='warning'):
            return
        delete_history(selection[0])
        self.load_history_data()

    # ------------------------------------------------------------ run state

    def update_loading_timer(self):
        """Update the elapsed time"""
        if self.analysis_start_time and self.is_running:
            elapsed = (datetime.now() - self.analysis_start_time).total_seconds()
            self.overlay_time_label.config(text=format_elapsed(elapsed))
            self.loading_timer = self.root.after(100, self.update_loading_timer)

    def set_form_enabled(self, enabled):
        for w in self.form_widgets:
            # Combobox first: ttk.Combobox is a subclass of tk.Entry
            if isinstance(w, ttk.Combobox):
                w.configure(state='readonly' if enabled else 'disabled')
            elif isinstance(w, tk.Entry):
                w.configure(state='normal' if enabled else 'disabled')
                w.wrapper.configure(bg=C["surface"] if enabled else C["surface2"])
            else:
                w.configure(state='normal' if enabled else 'disabled')

    def set_age_range(self, min_age, max_age):
        """Set age range from preset buttons"""
        self._set_entry(self.min_age_entry, min_age)
        self._set_entry(self.max_age_entry, max_age)
        self._sync_presets()

    # ------------------------------------------------------- clipboard menu

    def add_context_menu(self, entry_widget):
        """Add right-click context menu with Copy/Paste"""
        context_menu = tk.Menu(self.root, tearoff=0, font=self.fonts["body"] if hasattr(self, "fonts") else None)
        context_menu.add_command(label="Cut", command=lambda: self.cut_to_clipboard(entry_widget))
        context_menu.add_command(label="Copy", command=lambda: self.copy_to_clipboard(entry_widget))
        context_menu.add_command(label="Paste", command=lambda: self.paste_from_clipboard(entry_widget))
        context_menu.add_separator()
        context_menu.add_command(label="Select All", command=lambda: entry_widget.select_range(0, 'end'))

        def show_context_menu(event):
            context_menu.tk_popup(event.x_root, event.y_root)

        entry_widget.bind("<Button-3>", show_context_menu)  # Right-click on Windows/Linux
        entry_widget.bind("<Button-2>", show_context_menu)  # Right-click on macOS

        def select_all(e):
            entry_widget.select_range(0, 'end')
            entry_widget.icursor('end')
            return "break"

        entry_widget.bind("<Control-a>", select_all)
        entry_widget.bind("<Control-A>", select_all)

    def copy_to_clipboard(self, entry_widget):
        """Copy selected text to clipboard"""
        try:
            selected_text = entry_widget.selection_get()
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
        except tk.TclError:
            pass  # No text selected

    def paste_from_clipboard(self, entry_widget):
        """Paste text from clipboard (replacing any selection)"""
        try:
            clipboard_text = self.root.clipboard_get()
        except tk.TclError:
            return
        try:
            entry_widget.delete('sel.first', 'sel.last')
        except tk.TclError:
            pass
        entry_widget.insert('insert', clipboard_text)

    def cut_to_clipboard(self, entry_widget):
        """Cut selected text to clipboard"""
        try:
            selected_text = entry_widget.selection_get()
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
            entry_widget.delete('sel.first', 'sel.last')
        except tk.TclError:
            pass  # No text selected

    # ------------------------------------------------------------ progress

    def update_progress(self, current_name, step):
        """Progress callback for the analysis (called from the worker thread)"""
        self.current_name = current_name
        self.current_step = step
        self.root.after(0, self._update_progress_ui)

    def _update_progress_ui(self):
        """Update progress UI (must be called from main thread)"""
        if not self.is_running:
            return
        parts = self.current_name.split(" - ")
        name = parts[0]
        time = parts[1] if len(parts) > 1 else ""

        self.current_participant_label.config(text=name)

        if time and time not in ["No results", "Error"]:
            self.current_time_label.config(text=time, fg=C["success"])
        elif time == "No results":
            self.current_time_label.config(text="No results", fg=C["danger"])
        elif time == "Error":
            self.current_time_label.config(text="Error", fg=C["danger"])
        else:
            self.current_time_label.config(text="")

        self._set_phase(self.current_step)

    def _set_phase(self, step):
        """Thread-safe step change (call via root.after)"""
        messages = {
            1: "Scraping participants from the event page…",
            2: "Filtering runners by age, gender and distance…",
            3: "Fetching each runner's results and ranking best times…",
        }
        self.set_step(step)
        text = messages.get(step, "Processing…")
        self.status_detail.config(text=text)
        self.set_status(text, "busy")

    # ------------------------------------------------------------ run

    def run_analysis(self, edit_id=None):
        """Run the race analysis in a separate thread"""
        if self.is_running:
            return

        event_url = self.event_url_entry.get().strip()
        race_name = self.race_name_entry.get().strip()

        if not event_url:
            messagebox.showerror("Missing event URL", "Please enter an event URL.")
            self.event_url_entry.focus_set()
            return

        if not race_name:
            messagebox.showerror("Missing race name", "Please enter a race name.")
            self.race_name_entry.focus_set()
            return

        try:
            min_age = int(self.min_age_entry.get())
            max_age = int(self.max_age_entry.get())
            years_back = int(self.years_back_entry.get())
        except ValueError:
            messagebox.showerror("Invalid number", "Ages and years back must be whole numbers.")
            return

        if min_age > max_age:
            messagebox.showerror("Invalid age range", "Min age cannot be greater than max age.")
            return

        # Delete old Excel file if rerunning from history
        if edit_id:
            for run in load_history():
                if run.get('id') == edit_id:
                    old_file = run.get('file')
                    if old_file and os.path.exists(old_file):
                        try:
                            os.remove(old_file)
                            print(f"Deleted old Excel file: {old_file}")
                        except Exception as e:
                            print(f"Error deleting old file {old_file}: {e}")
                    break

        self.last_run = {
            "race_name": race_name, "min_age": min_age, "max_age": max_age,
            "gender": self.gender_var.get(), "category": self.category_var.get(),
            "years_back": years_back,
        }

        # Busy state
        self.is_running = True
        self.set_form_enabled(False)
        self.run_button.config(state='disabled', text="Running…")
        self.on_history_select(None)
        self.progress_bar.configure(mode='indeterminate')
        self.progress_bar.start(12)
        self.set_badge("Running", "running")
        self.current_participant_label.config(text="—")
        self.current_time_label.config(text="")
        self._set_phase(1)
        self.analysis_start_time = datetime.now()
        self.update_loading_timer()
        self.show_page("analysis")

        # Clear previous results
        for item in self.tree.get_children():
            self.tree.delete(item)

        thread = threading.Thread(target=self._run_analysis_thread,
                                  args=(event_url, race_name, min_age, max_age,
                                        self.gender_var.get(), self.race_keyword_var.get(),
                                        self.category_var.get(), years_back, edit_id))
        thread.daemon = True
        thread.start()

    def _run_analysis_thread(self, event_url, race_name, min_age, max_age, gender,
                             race_keyword, category, years_back, edit_id=None):
        """Run analysis in background thread"""
        success = False
        try:
            os.makedirs("excel", exist_ok=True)

            runner = best_race_results_per_participant(
                url=event_url,
                race_name=race_name,
                excel_path=True,
                years_back=years_back,
                progress_callback=self.update_progress
            )

            self.root.after(0, lambda: self._set_phase(1))
            _ = runner.scrape_participants_table()

            self.root.after(0, lambda: self._set_phase(2))
            current_year = datetime.now().year
            min_year = current_year - max_age
            max_year = current_year - min_age
            _ = runner.get_filtered_names(
                min_year=min_year,
                max_year=max_year,
                gender=gender,
                race_keyword=race_keyword
            )

            self.root.after(0, lambda: self._set_phase(3))
            df_best = runner.best_results_for_category(category)

            if df_best is None or df_best.empty:
                self.root.after(0, lambda: self._show_error("No results found for the selected filters."))
                return

            excel_files = sorted(
                [f for f in os.listdir("excel") if f.endswith(".xlsx") and race_name in f and not f.startswith("~$")],
                reverse=True
            )

            if not excel_files:
                self.root.after(0, lambda: self._show_error("The Excel file was not generated."))
                return

            self.current_excel_file = f"excel/{excel_files[0]}"

            history_entry = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "event_url": event_url,
                "race_name": race_name,
                "min_age": min_age,
                "max_age": max_age,
                "age_range": f"{min_age}-{max_age}",
                "gender": gender,
                "race_keyword": race_keyword,
                "category": category,
                "years_back": years_back,
                "file": self.current_excel_file,
            }
            save_history(history_entry)
            success = True

            self.root.after(0, lambda: self._display_results(df_best))
            self.root.after(0, self.load_history_data)

        except Exception as e:
            msg = f"{e}"
            self.root.after(0, lambda: self._show_error(msg))
        finally:
            self.root.after(0, lambda: self._analysis_complete(success))

    def _display_results(self, df):
        """Display results in the table"""
        for item in self.tree.get_children():
            self.tree.delete(item)

        columns_to_show = ["first_name", "last_name", "event_name", "date", "תוצאה מיטבית", "pace_k"]
        df_display = df[columns_to_show].copy()
        if 'date' in df_display.columns:
            df_display['date'] = df_display['date'].apply(format_date_only)

        podium = {0: 'gold', 1: 'silver', 2: 'bronze'}
        for i, (_, row) in enumerate(df_display.iterrows()):
            tag = podium.get(i, 'even' if i % 2 else 'odd')
            values = [i + 1] + ["" if pd.isna(row[c]) else row[c] for c in columns_to_show]
            self.tree.insert('', 'end', values=values, tags=(tag,))
        self._toggle_empty(self.tree, self.results_empty)

        # Stats
        seconds = df["תוצאה מיטבית_שניות"] if "תוצאה מיטבית_שניות" in df.columns else pd.Series(dtype=float)
        self.stat_values["runners"].config(text=str(len(df)))
        self.stat_values["fastest"].config(text=str(df["תוצאה מיטבית"].iloc[0]))
        self.stat_values["average"].config(text=format_seconds(seconds.mean()) if len(seconds) else "—")
        self.stat_values["third"].config(text=format_seconds(seconds.iloc[2]) if len(seconds) >= 3 else "—")

        # Header
        r = self.last_run or {}
        gender = "Women" if r.get("gender") == "female" else "Men"
        self.results_title.config(text=f"Top results — {r.get('race_name', '')}")
        self.results_subtitle.config(
            text=f"Best {r.get('category', '')}  ·  {gender} {r.get('min_age', '')}–{r.get('max_age', '')}"
                 f"  ·  last {r.get('years_back', '')} years  ·  ranked by best time")
        self.set_nav_badge("results", len(df))

        self.download_button.config(state='normal')
        self.new_analysis_button.config(state='normal')

        self.show_page("results")

    def _show_error(self, message):
        """Show error message"""
        self.set_badge("Failed", "error")
        self.status_detail.config(text=message)
        self.set_status("Analysis failed", "error")
        messagebox.showerror("Analysis failed", message)

    def _analysis_complete(self, success=False):
        """Called when analysis is complete"""
        self.is_running = False
        if self.loading_timer:
            self.root.after_cancel(self.loading_timer)
            self.loading_timer = None
        self.progress_bar.stop()
        self.progress_bar.configure(mode='determinate', value=100 if success else 0)
        self.set_form_enabled(True)
        self.run_button.config(state='normal', text="▶  Run analysis")
        self.on_history_select(None)

        if success:
            elapsed = (datetime.now() - self.analysis_start_time).total_seconds()
            self.set_step(4)
            self.set_badge("Done", "done")
            self.status_detail.config(text=f"Finished in {format_elapsed(elapsed)}. Results are on the Results tab.")
            self.set_status(f"Analysis complete in {elapsed:.1f}s", "ok")
            self.current_participant_label.config(text="—")
            self.current_time_label.config(text="")
            # Clear Event URL and Race Name fields
            self.event_url_entry.delete(0, 'end')
            self.race_name_entry.delete(0, 'end')

    def download_excel(self):
        """Download the Excel file"""
        if self.current_excel_file and os.path.exists(self.current_excel_file):
            file_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=os.path.basename(self.current_excel_file),
                filetypes=[("Excel files", "*.xlsx")]
            )
            if file_path:
                shutil.copy(self.current_excel_file, file_path)
                self.set_status(f"Saved {os.path.basename(file_path)}")
                messagebox.showinfo("Saved", f"File saved to:\n{file_path}")
        else:
            messagebox.showerror("File not found", "The Excel file no longer exists.")

    def reset_form(self):
        """Restore default form values"""
        self.event_url_entry.delete(0, tk.END)
        self.race_name_entry.delete(0, tk.END)
        self._set_entry(self.min_age_entry, '40')
        self._set_entry(self.max_age_entry, '49')
        self._set_entry(self.years_back_entry, '5')
        self.gender_var.set('male')
        self.race_keyword_var.set('10')
        self.category_var.set('10K')
        self._sync_presets()
        self.set_step(0)
        self.progress_bar.configure(value=0)
        self.set_badge("Idle", "idle")
        self.overlay_time_label.config(text="00:00.0")
        self.status_detail.config(text="Fill in the form and click Run analysis.")
        self.set_status("Ready")

    def new_analysis(self):
        """Clear fields and results for a new analysis"""
        self.reset_form()

        for item in self.tree.get_children():
            self.tree.delete(item)
        self._toggle_empty(self.tree, self.results_empty)
        for val in self.stat_values.values():
            val.config(text="—")
        self.results_title.config(text="Results")
        self.results_subtitle.config(text="Run an analysis to see the ranking here.")
        self.set_nav_badge("results", 0)

        self.download_button.config(state='disabled')
        self.new_analysis_button.config(state='disabled')

        self.show_page("analysis")
        self.event_url_entry.focus_set()


def _enable_high_dpi():
    """Render crisp text on Windows high-DPI displays (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    _enable_high_dpi()
    root = tk.Tk()
    app = RaceAnalyzerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()

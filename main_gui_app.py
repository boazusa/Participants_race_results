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
Version: 1.0.0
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
import json
import uuid
from datetime import datetime
import pandas as pd
from backend.race_analyzer_new import best_race_results_per_participant

HISTORY_FILE = "run_history.json"


def save_history(entry):
    """Save analysis entry to history file"""
    history = []

    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            try:
                history = json.load(f)
            except:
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
        except:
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


def format_date_only(date_str):
    """Format datetime string to show only date (YYYY-MM-DD)"""
    try:
        if pd.isna(date_str) or date_str == "":
            return ""
        if isinstance(date_str, str):
            # If it's already a string, try to parse it
            dt = pd.to_datetime(date_str)
            return dt.strftime('%Y-%m-%d')
        elif hasattr(date_str, 'strftime'):
            # If it's a datetime object
            return date_str.strftime('%Y-%m-%d')
        return str(date_str)
    except:
        return str(date_str)


def delete_history(row_id):
    """Delete a history entry by ID"""
    history = load_history()
    history = [h for h in history if str(h.get("id")) != str(row_id)]

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=4)


class RaceAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Race Analyzer - Professional Edition")
        self.root.geometry("900x700")
        self.root.minsize(800, 600)

        # Set theme colors
        self.colors = {
            'primary': '#2C3E50',
            'secondary': '#3498DB',
            'accent': '#E74C3C',
            'success': '#27AE60',
            'light': '#ECF0F1',
            'dark': '#2C3E50',
            'white': '#FFFFFF',
            'gray': '#95A5A6'
        }

        # Configure styles
        self.setup_styles()

        # Progress state
        self.current_name = ""
        self.current_step = 0
        self.is_running = False
        self.analysis_start_time = None
        self.loading_overlay = None
        self.loading_timer = None

        # Create main layout
        self.create_header()
        self.create_main_content()
        self.create_footer()
        self.create_loading_overlay()  # Create overlay last to ensure it's on top

    def setup_styles(self):
        """Configure ttk styles for a modern look"""
        style = ttk.Style()
        style.theme_use('clam')

        # Configure button styles
        style.configure('Primary.TButton',
                       background=self.colors['secondary'],
                       foreground='white',
                       font=('Segoe UI', 10, 'bold'),
                       padding=10,
                       borderwidth=0)
        style.map('Primary.TButton',
                 background=[('active', '#2980B9'),
                           ('pressed', '#1A5276')])

        style.configure('Success.TButton',
                       background=self.colors['success'],
                       foreground='white',
                       font=('Segoe UI', 10, 'bold'),
                       padding=10,
                       borderwidth=0)
        style.map('Success.TButton',
                 background=[('active', '#229954'),
                           ('pressed', '#1E8449')])

        style.configure('Accent.TButton',
                       background=self.colors['accent'],
                       foreground='white',
                       font=('Segoe UI', 10, 'bold'),
                       padding=10,
                       borderwidth=0)
        style.map('Accent.TButton',
                 background=[('active', '#C0392B'),
                           ('pressed', '#922B21')])

        # Configure frame styles
        style.configure('Card.TFrame',
                       background=self.colors['white'],
                       relief='flat')

        # Configure label styles
        style.configure('Header.TLabel',
                       font=('Segoe UI', 24, 'bold'),
                       foreground=self.colors['primary'],
                       background=self.colors['light'])

        style.configure('Section.TLabel',
                       font=('Segoe UI', 12, 'bold'),
                       foreground=self.colors['primary'],
                       background=self.colors['white'])

        style.configure('Field.TLabel',
                       font=('Segoe UI', 9),
                       foreground=self.colors['dark'],
                       background=self.colors['white'])

        # Configure entry styles
        style.configure('Modern.TEntry',
                       font=('Segoe UI', 10),
                       fieldbackground=self.colors['light'],
                       padding=8)

        # Configure combobox styles
        style.configure('Modern.TCombobox',
                       font=('Segoe UI', 10),
                       fieldbackground=self.colors['light'],
                       padding=8)

        # Configure progress bar
        style.configure('Modern.Horizontal.TProgressbar',
                       thickness=20,
                       troughcolor=self.colors['light'],
                       background=self.colors['secondary'])

    def create_header(self):
        """Create the header section"""
        header_frame = tk.Frame(self.root, bg=self.colors['primary'], height=80)
        header_frame.pack(fill='x', side='top')
        header_frame.pack_propagate(False)

        # Title
        title_label = tk.Label(
            header_frame,
            text="🏃 Race Analyzer",
            font=('Segoe UI', 24, 'bold'),
            bg=self.colors['primary'],
            fg=self.colors['white']
        )
        title_label.pack(side='left', padx=30, pady=20)

        # Subtitle
        subtitle_label = tk.Label(
            header_frame,
            text="Professional Race Analytics Platform",
            font=('Segoe UI', 10),
            bg=self.colors['primary'],
            fg=self.colors['gray']
        )
        subtitle_label.pack(side='left', padx=10, pady=25)

    def create_main_content(self):
        """Create the main content area"""
        main_frame = tk.Frame(self.root, bg=self.colors['light'])
        main_frame.pack(fill='both', expand=True, padx=20, pady=20)

        # Use notebook for tabs
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill='both', expand=True)

        # Analysis tab
        analysis_frame = tk.Frame(self.notebook, bg=self.colors['light'])
        self.notebook.add(analysis_frame, text='Analysis')

        # Input card
        input_card = tk.Frame(analysis_frame, bg=self.colors['white'], relief='raised', bd=1)
        input_card.pack(fill='x', padx=10, pady=(10, 15))

        # Input fields
        self.create_input_fields(input_card)

        # Progress section
        self.create_progress_section(analysis_frame)

        # Results tab
        results_frame = tk.Frame(self.notebook, bg=self.colors['light'])
        self.notebook.add(results_frame, text='Results')
        self.create_results_section(results_frame)

        # History tab
        history_frame = tk.Frame(self.notebook, bg=self.colors['light'])
        self.notebook.add(history_frame, text='History')
        self.create_history_section(history_frame)

    def create_input_fields(self, parent):
        """Create input field sections"""
        inner_frame = tk.Frame(parent, bg=self.colors['white'], padx=20, pady=20)
        inner_frame.pack(fill='both', expand=True)

        # Event Configuration
        self.create_section_label(inner_frame, "Event Configuration", 0, 0, 'w')

        # Event URL
        tk.Label(inner_frame, text="Event URL:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=1, column=0, sticky='w', pady=5)
        self.event_url_entry = tk.Entry(inner_frame, font=('Segoe UI', 10), bg=self.colors['light'],
                                        relief='solid', bd=1, width=50)
        self.event_url_entry.grid(row=1, column=1, columnspan=3, sticky='ew', pady=5, padx=(0, 20))
        self.add_context_menu(self.event_url_entry)

        # Race Name
        tk.Label(inner_frame, text="Race Name:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=2, column=0, sticky='w', pady=5)
        self.race_name_entry = tk.Entry(inner_frame, font=('Segoe UI', 10), bg=self.colors['light'],
                                        relief='solid', bd=1, width=50)
        self.race_name_entry.grid(row=2, column=1, columnspan=3, sticky='ew', pady=5, padx=(0, 20))
        self.add_context_menu(self.race_name_entry)

        # Filters section
        self.create_section_label(inner_frame, "Filters", 3, 0, 'w')

        # Age range
        tk.Label(inner_frame, text="Min Age:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=4, column=0, sticky='w', pady=5)
        self.min_age_entry = tk.Entry(inner_frame, font=('Segoe UI', 10), bg=self.colors['light'],
                                       relief='solid', bd=1, width=10)
        self.min_age_entry.insert(0, '40')
        self.min_age_entry.grid(row=4, column=1, sticky='w', pady=5, padx=(0, 10))
        self.add_context_menu(self.min_age_entry)

        tk.Label(inner_frame, text="Max Age:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=4, column=2, sticky='w', pady=5)
        self.max_age_entry = tk.Entry(inner_frame, font=('Segoe UI', 10), bg=self.colors['light'],
                                       relief='solid', bd=1, width=10)
        self.max_age_entry.insert(0, '49')
        self.max_age_entry.grid(row=4, column=3, sticky='w', pady=5, padx=(0, 20))
        self.add_context_menu(self.max_age_entry)

        # Age preset buttons
        preset_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        preset_frame.grid(row=5, column=0, columnspan=4, sticky='w', pady=5)

        presets = [('30-39', 30, 39), ('40-49', 40, 49), ('50-59', 50, 59), ('18-59', 18, 59)]
        for i, (text, min_a, max_a) in enumerate(presets):
            btn = tk.Button(preset_frame, text=text,
                          command=lambda ma=min_a, xa=max_a: self.set_age_range(ma, xa),
                          bg=self.colors['gray'], fg='white',
                          font=('Segoe UI', 8), relief='flat', padx=10, pady=2)
            btn.pack(side='left', padx=2)

        # Gender and Race Keyword
        tk.Label(inner_frame, text="Gender:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=6, column=0, sticky='w', pady=5)
        self.gender_var = tk.StringVar(value='male')
        gender_combo = ttk.Combobox(inner_frame, textvariable=self.gender_var,
                                   values=['male', 'female'], state='readonly',
                                   style='Modern.TCombobox', width=15)
        gender_combo.grid(row=6, column=1, sticky='w', pady=5, padx=(0, 10))

        tk.Label(inner_frame, text="Race Distance:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=6, column=2, sticky='w', pady=5)
        self.race_keyword_var = tk.StringVar(value='10')
        race_combo = ttk.Combobox(inner_frame, textvariable=self.race_keyword_var,
                                 values=['5', '10', '15', '21'], state='readonly',
                                 style='Modern.TCombobox', width=15)
        race_combo.grid(row=6, column=3, sticky='w', pady=5, padx=(0, 20))

        # Category and Years Back
        tk.Label(inner_frame, text="Category:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=7, column=0, sticky='w', pady=5)
        self.category_var = tk.StringVar(value='10K')
        category_combo = ttk.Combobox(inner_frame, textvariable=self.category_var,
                                     values=['5K', '10K', '15K', '21K'], state='readonly',
                                     style='Modern.TCombobox', width=15)
        category_combo.grid(row=7, column=1, sticky='w', pady=5, padx=(0, 10))

        tk.Label(inner_frame, text="Years Back:", font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).grid(row=7, column=2, sticky='w', pady=5)
        self.years_back_entry = tk.Entry(inner_frame, font=('Segoe UI', 10), bg=self.colors['light'],
                                         relief='solid', bd=1, width=10)
        self.years_back_entry.insert(0, '5')
        self.years_back_entry.grid(row=7, column=3, sticky='w', pady=5, padx=(0, 20))
        self.add_context_menu(self.years_back_entry)

        # Configure grid weights
        inner_frame.columnconfigure(1, weight=1)
        inner_frame.columnconfigure(3, weight=1)

        # Run button
        button_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        button_frame.grid(row=8, column=0, columnspan=4, pady=20)

        self.run_button = ttk.Button(button_frame, text="🚀 Run Analysis",
                                    style='Primary.TButton',
                                    command=self.run_analysis)
        self.run_button.pack(side='left', padx=5)

    def create_section_label(self, parent, text, row, col, sticky='w'):
        """Create a section label with underline"""
        frame = tk.Frame(parent, bg=self.colors['white'])
        frame.grid(row=row, column=col, columnspan=4, sticky=sticky, pady=(15, 10))

        label = tk.Label(frame, text=text, font=('Segoe UI', 12, 'bold'),
                        bg=self.colors['white'], fg=self.colors['primary'])
        label.pack(side='left')

        # Underline
        separator = tk.Frame(frame, bg=self.colors['secondary'], height=2)
        separator.pack(side='left', fill='x', expand=True, padx=10)

    def create_progress_section(self, parent):
        """Create progress display section"""
        progress_card = tk.Frame(parent, bg=self.colors['white'], relief='raised', bd=1)
        progress_card.pack(fill='x', pady=(0, 15))

        inner_frame = tk.Frame(progress_card, bg=self.colors['white'], padx=20, pady=15)
        inner_frame.pack(fill='both', expand=True)

        # Progress bar
        self.progress_bar = ttk.Progressbar(inner_frame, style='Modern.Horizontal.TProgressbar',
                                          mode='indeterminate')
        self.progress_bar.pack(fill='x', pady=(0, 10))

        # Status labels
        self.status_label = tk.Label(inner_frame, text="Ready to analyze",
                                    font=('Segoe UI', 10),
                                    bg=self.colors['white'], fg=self.colors['dark'])
        self.status_label.pack(anchor='w')

        self.current_participant_label = tk.Label(inner_frame, text="",
                                                  font=('Segoe UI', 9),
                                                  bg=self.colors['white'], fg=self.colors['secondary'])
        self.current_participant_label.pack(anchor='w')

        self.current_time_label = tk.Label(inner_frame, text="",
                                          font=('Segoe UI', 9, 'bold'),
                                          bg=self.colors['white'], fg=self.colors['success'])
        self.current_time_label.pack(anchor='w')

    def create_results_section(self, parent):
        """Create results display section"""
        results_card = tk.Frame(parent, bg=self.colors['white'], relief='raised', bd=1)
        results_card.pack(fill='both', expand=True)

        inner_frame = tk.Frame(results_card, bg=self.colors['white'], padx=20, pady=15)
        inner_frame.pack(fill='both', expand=True)

        # Results header
        header_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        header_frame.pack(fill='x', pady=(0, 10))

        tk.Label(header_frame, text="🏆 Top Results", font=('Segoe UI', 14, 'bold'),
                bg=self.colors['white'], fg=self.colors['primary']).pack(side='left')

        # Stats frame
        self.stats_frame = tk.Frame(header_frame, bg=self.colors['white'])
        self.stats_frame.pack(side='right')

        # Results table
        table_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        table_frame.pack(fill='both', expand=True)

        # Create Treeview with scrollbar
        columns = ('first_name', 'last_name', 'event_name', 'date', 'result', 'pace')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)

        # Define column headings
        self.tree.heading('first_name', text='First Name')
        self.tree.heading('last_name', text='Last Name')
        self.tree.heading('event_name', text='Event')
        self.tree.heading('date', text='Date')
        self.tree.heading('result', text='Result')
        self.tree.heading('pace', text='Pace (min/km)')

        # Configure column widths
        self.tree.column('first_name', width=100)
        self.tree.column('last_name', width=100)
        self.tree.column('event_name', width=200)
        self.tree.column('date', width=100)
        self.tree.column('result', width=80)
        self.tree.column('pace', width=80)

        # Scrollbar
        scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        # Pack
        self.tree.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        # Action buttons
        button_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        button_frame.pack(fill='x', pady=(10, 0))

        self.download_button = ttk.Button(button_frame, text="⬇ Download Excel",
                                        style='Success.TButton',
                                        command=self.download_excel,
                                        state='disabled')
        self.download_button.pack(side='left', padx=5)

        self.new_analysis_button = ttk.Button(button_frame, text="🔄 New Analysis",
                                             style='Accent.TButton',
                                             command=self.new_analysis,
                                             state='disabled')
        self.new_analysis_button.pack(side='left', padx=5)

        self.current_excel_file = None

    def create_history_section(self, parent):
        """Create history section with previous runs"""
        history_card = tk.Frame(parent, bg=self.colors['white'], relief='raised', bd=1)
        history_card.pack(fill='both', expand=True, padx=10, pady=10)

        inner_frame = tk.Frame(history_card, bg=self.colors['white'], padx=20, pady=15)
        inner_frame.pack(fill='both', expand=True)

        # Header
        header_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        header_frame.pack(fill='x', pady=(0, 10))

        tk.Label(header_frame, text="📜 Analysis History", font=('Segoe UI', 14, 'bold'),
                bg=self.colors['white'], fg=self.colors['primary']).pack(side='left')

        refresh_btn = ttk.Button(header_frame, text="🔄 Refresh", style='Primary.TButton',
                               command=self.refresh_history)
        refresh_btn.pack(side='right')

        # History table
        table_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        table_frame.pack(fill='both', expand=True)

        columns = ('timestamp', 'race_name', 'category', 'age_range', 'actions')
        self.history_tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=15)

        self.history_tree.heading('timestamp', text='Date')
        self.history_tree.heading('race_name', text='Race')
        self.history_tree.heading('category', text='Category')
        self.history_tree.heading('age_range', text='Age Range')
        self.history_tree.heading('actions', text='Actions')

        self.history_tree.column('timestamp', width=150)
        self.history_tree.column('race_name', width=150)
        self.history_tree.column('category', width=80)
        self.history_tree.column('age_range', width=80)
        self.history_tree.column('actions', width=250)

        # Scrollbar
        history_scrollbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=history_scrollbar.set)

        self.history_tree.pack(side='left', fill='both', expand=True)
        history_scrollbar.pack(side='right', fill='y')

        # Store table_frame reference
        self.history_table_frame = table_frame

        # Add history action buttons
        history_actions_frame = tk.Frame(inner_frame, bg=self.colors['white'])
        history_actions_frame.pack(fill='x', pady=(10, 0))

        tk.Label(history_actions_frame, text="Actions:", font=('Segoe UI', 9, 'bold'),
                bg=self.colors['white'], fg=self.colors['dark']).pack(side='left', padx=5)

        self.history_download_btn = ttk.Button(history_actions_frame, text="⬇ Download",
                                               style='Success.TButton',
                                               command=self.history_download,
                                               state='disabled')
        self.history_download_btn.pack(side='left', padx=2)

        self.history_rerun_btn = ttk.Button(history_actions_frame, text="🔄 Rerun",
                                            style='Primary.TButton',
                                            command=self.history_rerun,
                                            state='disabled')
        self.history_rerun_btn.pack(side='left', padx=2)

        self.history_edit_btn = ttk.Button(history_actions_frame, text="✏️ Edit & Rerun",
                                          style='Primary.TButton',
                                          command=self.history_edit,
                                          state='disabled')
        self.history_edit_btn.pack(side='left', padx=2)

        self.history_delete_btn = ttk.Button(history_actions_frame, text="🗑️ Delete",
                                            style='Accent.TButton',
                                            command=self.history_delete,
                                            state='disabled')
        self.history_delete_btn.pack(side='left', padx=2)

        # Bind selection event
        self.history_tree.bind('<<TreeviewSelect>>', self.on_history_select)

        # Load history
        self.load_history_data()

    def refresh_history(self):
        """Refresh history data"""
        self.load_history_data()

    def load_history_data(self):
        """Load and display history data"""
        # Clear existing items
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        history = load_history()

        for run in history:
            self.history_tree.insert('', 'end', values=(
                run.get('timestamp', ''),
                run.get('race_name', ''),
                f"{run.get('race_keyword', '')}K",
                run.get('age_range', ''),
                run.get('id', '')
            ))

    def on_history_select(self, event):
        """Handle history row selection"""
        selection = self.history_tree.selection()
        if selection:
            self.history_download_btn.config(state='normal')
            self.history_rerun_btn.config(state='normal')
            self.history_edit_btn.config(state='normal')
            self.history_delete_btn.config(state='normal')
        else:
            self.history_download_btn.config(state='disabled')
            self.history_rerun_btn.config(state='disabled')
            self.history_edit_btn.config(state='disabled')
            self.history_delete_btn.config(state='disabled')

    def history_download(self):
        """Download Excel file from selected history entry"""
        selection = self.history_tree.selection()
        if not selection:
            return

        item = self.history_tree.item(selection[0])
        run_id = item['values'][4]

        history = load_history()
        for run in history:
            if run.get('id') == run_id:
                file_path = run.get('file')
                if file_path and os.path.exists(file_path):
                    save_path = filedialog.asksaveasfilename(
                        defaultextension=".xlsx",
                        initialfile=os.path.basename(file_path),
                        filetypes=[("Excel files", "*.xlsx")]
                    )
                    if save_path:
                        import shutil
                        shutil.copy(file_path, save_path)
                        messagebox.showinfo("Success", f"File saved to {save_path}")
                else:
                    messagebox.showerror("Error", "Excel file not found")
                break

    def history_rerun(self):
        """Rerun analysis from selected history entry"""
        selection = self.history_tree.selection()
        if not selection:
            return

        item = self.history_tree.item(selection[0])
        run_id = item['values'][4]

        history = load_history()
        for run in history:
            if run.get('id') == run_id:
                # Populate fields
                self.event_url_entry.delete(0, tk.END)
                self.event_url_entry.insert(0, run.get('event_url', ''))

                self.race_name_entry.delete(0, tk.END)
                self.race_name_entry.insert(0, run.get('race_name', ''))

                self.min_age_entry.delete(0, tk.END)
                self.min_age_entry.insert(0, str(run.get('min_age', '')))

                self.max_age_entry.delete(0, tk.END)
                self.max_age_entry.insert(0, str(run.get('max_age', '')))

                self.gender_var.set(run.get('gender', 'male'))
                self.race_keyword_var.set(run.get('race_keyword', '10'))
                self.category_var.set(run.get('category', '10K'))

                self.years_back_entry.delete(0, tk.END)
                self.years_back_entry.insert(0, str(run.get('years_back', '5')))

                # Switch to analysis tab and run
                self.notebook.select(0)  # Analysis tab (index 0)
                self.run_analysis(edit_id=run_id)
                break

    def history_edit(self):
        """Edit and rerun from selected history entry"""
        selection = self.history_tree.selection()
        if not selection:
            return

        item = self.history_tree.item(selection[0])
        run_id = item['values'][4]

        history = load_history()
        for run in history:
            if run.get('id') == run_id:
                # Populate fields (same as rerun, but allows editing before running)
                self.event_url_entry.delete(0, tk.END)
                self.event_url_entry.insert(0, run.get('event_url', ''))

                self.race_name_entry.delete(0, tk.END)
                self.race_name_entry.insert(0, run.get('race_name', ''))

                self.min_age_entry.delete(0, tk.END)
                self.min_age_entry.insert(0, str(run.get('min_age', '')))

                self.max_age_entry.delete(0, tk.END)
                self.max_age_entry.insert(0, str(run.get('max_age', '')))

                self.gender_var.set(run.get('gender', 'male'))
                self.race_keyword_var.set(run.get('race_keyword', '10'))
                self.category_var.set(run.get('category', '10K'))

                self.years_back_entry.delete(0, tk.END)
                self.years_back_entry.insert(0, str(run.get('years_back', '5')))

                # Switch to analysis tab (user can edit fields before running)
                self.notebook.select(0)  # Analysis tab
                messagebox.showinfo("Edit Mode", "Fields populated. Edit as needed and click Run Analysis.")
                break

    def history_delete(self):
        """Delete selected history entry"""
        selection = self.history_tree.selection()
        if not selection:
            return

        if not messagebox.askyesno("Confirm", "Delete this history record?"):
            return

        item = self.history_tree.item(selection[0])
        run_id = item['values'][4]

        delete_history(run_id)
        self.load_history_data()

    def create_footer(self):
        """Create the footer"""
        footer_frame = tk.Frame(self.root, bg=self.colors['primary'], height=40)
        footer_frame.pack(fill='x', side='bottom')
        footer_frame.pack_propagate(False)

        tk.Label(footer_frame, text="Built by Boaz Bilgory | Version 1.0.0",
                font=('Segoe UI', 8),
                bg=self.colors['primary'], fg=self.colors['gray']).pack(pady=10)

    def create_loading_overlay(self):
        """Create a loading overlay similar to the web app"""
        # Use a solid dark color (tkinter doesn't support RGBA)
        self.loading_overlay = tk.Frame(self.root, bg='#2C3E50')
        self.loading_overlay.place(relx=0.5, rely=0.5, anchor='center', relwidth=1, relheight=1)
        self.loading_overlay.place_forget()  # Hide initially

        # Loading box
        loading_box = tk.Frame(self.loading_overlay, bg='white', relief='raised', bd=2,
                             padx=40, pady=30)
        loading_box.place(relx=0.5, rely=0.5, anchor='center')

        # Spinner animation (using a label with changing text)
        self.spinner_label = tk.Label(loading_box, text="⏳", font=('Segoe UI', 48),
                                    bg='white', fg=self.colors['secondary'])
        self.spinner_label.pack(pady=(0, 10))

        # Title
        tk.Label(loading_box, text="Processing Data", font=('Segoe UI', 20, 'bold'),
                bg='white', fg=self.colors['primary']).pack(pady=(0, 15))

        # Step indicator
        self.overlay_step_label = tk.Label(loading_box, text="Initializing...",
                                           font=('Segoe UI', 12),
                                           bg='white', fg=self.colors['gray'])
        self.overlay_step_label.pack(pady=(0, 10))

        # Elapsed time
        self.overlay_time_label = tk.Label(loading_box, text="⏱ 0.0 seconds",
                                          font=('Segoe UI', 14, 'bold'),
                                          bg='white', fg=self.colors['primary'])
        self.overlay_time_label.pack(pady=(0, 15))

        # Current participant
        self.overlay_participant_label = tk.Label(loading_box, text="",
                                                font=('Segoe UI', 12),
                                                bg='white', fg=self.colors['secondary'])
        self.overlay_participant_label.pack(pady=(0, 5))

        # Current time
        self.overlay_time_result_label = tk.Label(loading_box, text="",
                                                  font=('Segoe UI', 14, 'bold'),
                                                  bg='white', fg=self.colors['success'])
        self.overlay_time_result_label.pack(pady=(0, 20))

        # Progress bar
        self.overlay_progress = ttk.Progressbar(loading_box, style='Modern.Horizontal.TProgressbar',
                                              mode='indeterminate', length=300)
        self.overlay_progress.pack(pady=(0, 10))
        self.overlay_progress.pack_forget()  # Hide initially

    def show_loading_overlay(self):
        """Show the loading overlay"""
        self.loading_overlay.place(relx=0.5, rely=0.5, anchor='center', relwidth=1, relheight=1)
        self.analysis_start_time = datetime.now()
        self.update_loading_timer()
        self.overlay_progress.pack(pady=(0, 10))
        self.overlay_progress.start(10)

        # Start spinner animation
        self.spinner_frames = ["⏳", "⌛", "⏳", "⌛"]
        self.spinner_index = 0
        self.animate_spinner()

    def hide_loading_overlay(self):
        """Hide the loading overlay"""
        self.loading_overlay.place_forget()
        self.overlay_progress.stop()
        self.overlay_progress.pack_forget()
        if self.loading_timer:
            self.root.after_cancel(self.loading_timer)
            self.loading_timer = None

    def update_loading_timer(self):
        """Update the elapsed time in the overlay"""
        if self.analysis_start_time:
            elapsed = (datetime.now() - self.analysis_start_time).total_seconds()
            self.overlay_time_label.config(text=f"⏱ {elapsed:.1f} seconds")
            self.loading_timer = self.root.after(100, self.update_loading_timer)

    def animate_spinner(self):
        """Animate the spinner icon"""
        if self.is_running:
            self.spinner_index = (self.spinner_index + 1) % len(self.spinner_frames)
            self.spinner_label.config(text=self.spinner_frames[self.spinner_index])
            self.root.after(500, self.animate_spinner)

    def set_age_range(self, min_age, max_age):
        """Set age range from preset buttons"""
        self.min_age_entry.delete(0, tk.END)
        self.min_age_entry.insert(0, str(min_age))
        self.max_age_entry.delete(0, tk.END)
        self.max_age_entry.insert(0, str(max_age))

    def add_context_menu(self, entry_widget):
        """Add right-click context menu with Copy/Paste"""
        context_menu = tk.Menu(self.root, tearoff=0)
        context_menu.add_command(label="Copy", command=lambda: self.copy_to_clipboard(entry_widget))
        context_menu.add_command(label="Paste", command=lambda: self.paste_from_clipboard(entry_widget))
        context_menu.add_separator()
        context_menu.add_command(label="Cut", command=lambda: self.cut_to_clipboard(entry_widget))
        context_menu.add_command(label="Select All", command=lambda: entry_widget.select_range(0, 'end'))

        def show_context_menu(event):
            context_menu.post(event.x_root, event.y_root)

        entry_widget.bind("<Button-3>", show_context_menu)  # Right-click on Windows/Linux
        entry_widget.bind("<Button-2>", show_context_menu)  # Right-click on macOS

        # Also bind Ctrl+V for paste
        entry_widget.bind("<Control-v>", lambda e: self.paste_from_clipboard(entry_widget))
        entry_widget.bind("<Control-V>", lambda e: self.paste_from_clipboard(entry_widget))
        # Bind Ctrl+C for copy
        entry_widget.bind("<Control-c>", lambda e: self.copy_to_clipboard(entry_widget))
        entry_widget.bind("<Control-C>", lambda e: self.copy_to_clipboard(entry_widget))
        # Bind Ctrl+X for cut
        entry_widget.bind("<Control-x>", lambda e: self.cut_to_clipboard(entry_widget))
        entry_widget.bind("<Control-X>", lambda e: self.cut_to_clipboard(entry_widget))
        # Bind Ctrl+A for select all
        entry_widget.bind("<Control-a>", lambda e: entry_widget.select_range(0, 'end'))
        entry_widget.bind("<Control-A>", lambda e: entry_widget.select_range(0, 'end'))

    def copy_to_clipboard(self, entry_widget):
        """Copy selected text to clipboard"""
        try:
            selected_text = entry_widget.selection_get()
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
        except:
            pass  # No text selected

    def paste_from_clipboard(self, entry_widget):
        """Paste text from clipboard"""
        try:
            clipboard_text = self.root.clipboard_get()
            entry_widget.insert('insert', clipboard_text)
        except:
            pass  # Nothing in clipboard

    def cut_to_clipboard(self, entry_widget):
        """Cut selected text to clipboard"""
        try:
            selected_text = entry_widget.selection_get()
            self.root.clipboard_clear()
            self.root.clipboard_append(selected_text)
            entry_widget.delete('sel.first', 'sel.last')
        except:
            pass  # No text selected

    def update_progress(self, current_name, step):
        """Progress callback for the analysis"""
        self.current_name = current_name
        self.current_step = step

        # Update UI from main thread
        self.root.after(0, self._update_progress_ui)

    def _update_progress_ui(self):
        """Update progress UI (must be called from main thread)"""
        # Parse name and time
        parts = self.current_name.split(" - ")
        name = parts[0]
        time = parts[1] if len(parts) > 1 else ""

        self.current_participant_label.config(text=f"Processing: {name}")

        if time and time not in ["No results", "Error"]:
            self.current_time_label.config(text=f"Time: {time}", fg=self.colors['success'])
        elif time == "No results":
            self.current_time_label.config(text="No results found", fg=self.colors['accent'])
        elif time == "Error":
            self.current_time_label.config(text="Error fetching data", fg=self.colors['accent'])
        else:
            self.current_time_label.config(text="")

        # Update status based on step
        step_messages = {
            1: "Scraping participants...",
            2: "Filtering runners...",
            3: "Calculating best results..."
        }
        step_text = step_messages.get(self.current_step, "Processing...")
        self.status_label.config(text=step_text)

        # Update overlay
        if self.loading_overlay and self.is_running:
            self.overlay_step_label.config(text=step_text)
            self.overlay_participant_label.config(text=f"Processing: {name}")

            if time and time not in ["No results", "Error"]:
                self.overlay_time_result_label.config(text=f"Time: {time}", fg=self.colors['success'])
            elif time == "No results":
                self.overlay_time_result_label.config(text="No results found", fg=self.colors['accent'])
            elif time == "Error":
                self.overlay_time_result_label.config(text="Error fetching data", fg=self.colors['accent'])
            else:
                self.overlay_time_result_label.config(text="")

    def run_analysis(self, edit_id=None):
        """Run the race analysis in a separate thread"""
        if self.is_running:
            return

        # Validate inputs
        event_url = self.event_url_entry.get().strip()
        race_name = self.race_name_entry.get().strip()

        if not event_url:
            messagebox.showerror("Error", "Please enter an event URL")
            return

        if not race_name:
            messagebox.showerror("Error", "Please enter a race name")
            return

        try:
            min_age = int(self.min_age_entry.get())
            max_age = int(self.max_age_entry.get())
            years_back = int(self.years_back_entry.get())
        except ValueError:
            messagebox.showerror("Error", "Please enter valid numbers for age and years back")
            return

        # Delete old Excel file if rerunning from history
        if edit_id:
            history = load_history()
            for run in history:
                if run.get('id') == edit_id:
                    old_file = run.get('file')
                    if old_file and os.path.exists(old_file):
                        try:
                            os.remove(old_file)
                            print(f"Deleted old Excel file: {old_file}")
                        except Exception as e:
                            print(f"Error deleting old file {old_file}: {e}")
                    break

        # Disable button and start progress
        self.is_running = True
        self.run_button.config(state='disabled')
        self.progress_bar.start(10)
        self.status_label.config(text="Starting analysis...")

        # Show loading overlay
        self.show_loading_overlay()

        # Clear previous results
        for item in self.tree.get_children():
            self.tree.delete(item)
        for widget in self.stats_frame.winfo_children():
            widget.destroy()

        # Run analysis in thread
        thread = threading.Thread(target=self._run_analysis_thread,
                                args=(event_url, race_name, min_age, max_age,
                                      self.gender_var.get(), self.race_keyword_var.get(),
                                      self.category_var.get(), years_back, edit_id))
        thread.daemon = True
        thread.start()

    def _run_analysis_thread(self, event_url, race_name, min_age, max_age, gender,
                           race_keyword, category, years_back, edit_id=None):
        """Run analysis in background thread"""
        try:
            # Ensure output directory exists
            os.makedirs("excel", exist_ok=True)

            # Run analysis
            runner = best_race_results_per_participant(
                url=event_url,
                race_name=race_name,
                excel_path=True,
                years_back=years_back,
                progress_callback=self.update_progress
            )

            # Scrape participants
            self.root.after(0, lambda: self.status_label.config(text="Scraping participants..."))
            _ = runner.scrape_participants_table()

            # Filter names
            self.root.after(0, lambda: self.status_label.config(text="Filtering names..."))
            current_year = datetime.now().year
            min_year = current_year - max_age
            max_year = current_year - min_age
            _ = runner.get_filtered_names(
                min_year=min_year,
                max_year=max_year,
                gender=gender,
                race_keyword=race_keyword
            )

            # Compute best results
            self.root.after(0, lambda: self.status_label.config(text="Calculating best results..."))
            df_best = runner.best_results_for_category(category)

            if df_best is None or df_best.empty:
                self.root.after(0, lambda: self._show_error("No results found for the selected filters"))
                return

            # Find the generated Excel file
            excel_files = sorted(
                [f for f in os.listdir("excel") if f.endswith(".xlsx") and race_name in f and not f.startswith("~$")],
                reverse=True
            )

            if not excel_files:
                self.root.after(0, lambda: self._show_error("Excel file was not generated"))
                return

            self.current_excel_file = f"excel/{excel_files[0]}"

            # Save to history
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

            # Update UI with results
            self.root.after(0, lambda: self._display_results(df_best))
            self.root.after(0, lambda: self.load_history_data())

        except Exception as e:
            self.root.after(0, lambda: self._show_error(f"Error: {str(e)}"))
        finally:
            self.root.after(0, self._analysis_complete)

    def _display_results(self, df):
        """Display results in the table"""
        # Clear existing items
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Columns to show
        columns_to_show = {
            "first_name": "שם פרטי",
            "last_name": "שם משפחה",
            "event_name": "מרוץ",
            "date": "תאריך",
            "תוצאה מיטבית": "result",
            "pace_k": "pace"
        }

        # # Display top 10
        # df_display = df[list(columns_to_show.keys())].head(10).copy()
        # Display all participants (not just top 10)
        df_display = df[list(columns_to_show.keys())].copy()

        # Format date to show only date (not time)
        if 'date' in df_display.columns:
            df_display['date'] = df_display['date'].apply(format_date_only)

        for _, row in df_display.iterrows():
            self.tree.insert('', 'end', values=tuple(row[col] for col in columns_to_show.keys()))

        # Calculate stats
        total_runners = len(df)
        fastest_time = df["תוצאה מיטבית"].iloc[0]
        avg_time_seconds = df["תוצאה מיטבית_שניות"].mean()

        # Format average time
        def format_seconds(value):
            if pd.isna(value):
                return ""
            seconds = float(value)
            h = int(seconds // 3600)
            m = int((seconds % 3600) // 60)
            s = int(seconds % 60)
            if h > 0:
                return f"{h:02d}:{m:02d}:{s:02d}"
            return f"{m:02d}:{s:02d}"

        avg_time = format_seconds(avg_time_seconds)

        # Display stats
        stats_text = f"Showing all {total_runners} runners | Fastest: {fastest_time} | Avg: {avg_time}"
        tk.Label(self.stats_frame, text=stats_text, font=('Segoe UI', 9),
                bg=self.colors['white'], fg=self.colors['dark']).pack()

        # Enable buttons
        self.download_button.config(state='normal')
        self.new_analysis_button.config(state='normal')

        # Switch to Results tab
        self.notebook.select(1)  # Index 1 is the Results tab

    def _show_error(self, message):
        """Show error message"""
        messagebox.showerror("Error", message)
        self.status_label.config(text="Analysis failed")
        self.hide_loading_overlay()

    def _analysis_complete(self):
        """Called when analysis is complete"""
        self.is_running = False
        self.run_button.config(state='normal')
        self.progress_bar.stop()
        self.status_label.config(text="Analysis complete")
        self.current_participant_label.config(text="")
        self.current_time_label.config(text="")

        # Hide loading overlay
        self.hide_loading_overlay()

    def download_excel(self):
        """Download the Excel file"""
        if self.current_excel_file and os.path.exists(self.current_excel_file):
            file_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                initialfile=os.path.basename(self.current_excel_file),
                filetypes=[("Excel files", "*.xlsx")]
            )
            if file_path:
                import shutil
                shutil.copy(self.current_excel_file, file_path)
                messagebox.showinfo("Success", f"File saved to {file_path}")

    def new_analysis(self):
        """Clear fields for new analysis"""
        self.event_url_entry.delete(0, tk.END)
        self.race_name_entry.delete(0, tk.END)
        self.min_age_entry.delete(0, tk.END)
        self.min_age_entry.insert(0, '40')
        self.max_age_entry.delete(0, tk.END)
        self.max_age_entry.insert(0, '49')
        self.years_back_entry.delete(0, tk.END)
        self.years_back_entry.insert(0, '5')

        # Clear results
        for item in self.tree.get_children():
            self.tree.delete(item)
        for widget in self.stats_frame.winfo_children():
            widget.destroy()

        # Disable buttons
        self.download_button.config(state='disabled')
        self.new_analysis_button.config(state='disabled')

        self.status_label.config(text="Ready to analyze")

        # Switch to Analysis tab
        self.notebook.select(0)  # Analysis tab


def main():
    root = tk.Tk()
    app = RaceAnalyzerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()

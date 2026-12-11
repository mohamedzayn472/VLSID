"""Tkinter desktop dashboard for ThermoSeal TSW1 verification, E1/E2 attacks, and Pilot Gate."""

from __future__ import annotations

import queue
import random
import threading
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Dict, List, Optional

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .config import AppConfig, SecurityConfig
from .database import DatabaseManager
from .pilot_variance import PilotVarianceAnalyzer, THERMAL_FEATURES
from .protocol import PUBLIC_FIXTURE_KEY, TSW1Protocol
from .serial_receiver import SerialFrameReceiver, list_serial_ports
from .simulator import DEFAULT_PILOT_SENSORS, TSW1Simulator
from .unattended_trials import TrialConfig, UnattendedTrialRunner
from .verifier import TSW1Verifier, VerificationContext, VerificationResult


class VDashboardApp:
    """Main Tkinter desktop application for ThermoSeal verification and Pilot Gate."""

    def __init__(self, root: tk.Tk, config: Optional[AppConfig] = None) -> None:
        self.root = root
        self.config = config or AppConfig()
        self.config.paths.ensure_directories()

        self.root.title("ThermoSeal V (NO BOARD) — TSW1 Verifier, E1/E2 Attacks & Pilot Gate")
        self.root.geometry("1320x860")
        self.root.minsize(1060, 720)

        self.db = DatabaseManager(self.config.paths.db_path)
        self.protocol = TSW1Protocol(self.config.protocol)
        self.verifier = TSW1Verifier(
            db=self.db,
            freshness_db_path=self.config.paths.freshness_db_path,
            security_config=self.config.security,
            protocol=self.protocol,
        )
        self.simulator = (
            TSW1Simulator(key=self.config.security.resolve_key_bytes(), cache_dir=self.config.paths.cache_dir)
            if self.config.security.synthetic_mode else None
        )
        self.analyzer = PilotVarianceAnalyzer(self.db)

        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.receiver = SerialFrameReceiver(
            verifier=self.verifier,
            serial_config=self.config.serial,
            protocol_config=self.config.protocol,
            on_frame=lambda res: self._ui_queue.put(("frame", res)),
            on_status=lambda msg: self._ui_queue.put(("status", msg)),
        )
        self.trial_runner: Optional[UnattendedTrialRunner] = None
        self.current_run_id: str = "-"
        self._last_report: Optional[Dict[str, Any]] = None

        self._configure_style()
        self._build_ui()
        self._refresh_ports()
        self._refresh_dashboard_counts()
        self._refresh_filter_options()
        self._refresh_database_tables()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(150, self._poll_ui_queue)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("CardValue.TLabel", font=("Segoe UI", 16, "bold"), foreground="#1A2B4C")
        style.configure("Header.TLabel", font=("Segoe UI", 13, "bold"), foreground="#1A2B4C")
        style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"), foreground="#243B55")

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(12, 8))
        header.pack(fill=tk.X)
        ttk.Label(
            header,
            text="ThermoSeal V (NO BOARD) — Canonical TSW1 Receiver, E1/E2 Attacks & Pilot Gate",
            style="Header.TLabel",
        ).pack(side=tk.LEFT)
        origin_lbl = "SYNTHETIC SIMULATION MODE" if self.config.security.synthetic_mode else "BOARD KEY MODE"
        self.db_path_var = tk.StringVar(
            value=f"{origin_lbl} | DB: {self.config.paths.db_path.name}"
        )
        ttk.Label(header, textvariable=self.db_path_var).pack(side=tk.RIGHT)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.tab_dashboard = ttk.Frame(self.notebook, padding=12)
        self.tab_serial = ttk.Frame(self.notebook, padding=12)
        self.tab_trials = ttk.Frame(self.notebook, padding=12)
        self.tab_database = ttk.Frame(self.notebook, padding=12)
        self.tab_analysis = ttk.Frame(self.notebook, padding=12)

        self.notebook.add(self.tab_dashboard, text="Dashboard")
        self.notebook.add(self.tab_serial, text="Serial Monitor")
        if self.simulator is not None:
            self.notebook.add(self.tab_trials, text="Synthetic Trials")
        self.notebook.add(self.tab_database, text="Database")
        self.notebook.add(self.tab_analysis, text="Pilot Gate & Variance")

        self._build_dashboard_tab()
        self._build_serial_tab()
        if self.simulator is not None:
            self._build_trials_tab()
        self._build_database_tab()
        self._build_analysis_tab()

    # ------------------------------------------------------------------ Dashboard
    def _build_dashboard_tab(self) -> None:
        cards_frame = ttk.Frame(self.tab_dashboard)
        cards_frame.pack(fill=tk.X, pady=(0, 12))
        for col in range(3):
            cards_frame.columnconfigure(col, weight=1)

        self.var_receiver_status = tk.StringVar(value="IDLE (TSW1 Ready)")
        self.var_current_run = tk.StringVar(value="-")
        self.var_e1_count = tk.StringVar(value="0")
        self.var_e2_count = tk.StringVar(value="0")
        self.var_accepted_count = tk.StringVar(value="0")
        self.var_rejected_count = tk.StringVar(value="0")

        cards = [
            ("Receiver Status", self.var_receiver_status, 0, 0),
            ("Current Run ID", self.var_current_run, 0, 1),
            ("Accepted Frames (Run)", self.var_accepted_count, 0, 2),
            ("E1 Fixed-Res Attempts", self.var_e1_count, 1, 0),
            ("E2 Replay Attempts", self.var_e2_count, 1, 1),
            ("Rejected Attempts (Run)", self.var_rejected_count, 1, 2),
        ]
        for title, var, r, c in cards:
            card = ttk.LabelFrame(cards_frame, text=title, padding=12)
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            ttk.Label(card, textvariable=var, style="CardValue.TLabel").pack(anchor=tk.W)

        quick = ttk.LabelFrame(self.tab_dashboard, text="Quick No-Board TSW1 Workflows", padding=10)
        quick.pack(fill=tk.X, pady=(0, 12))
        ttk.Button(
            quick,
            text="Simulate 3-Sensor × 20-Cycle Pilot Gate Dataset (TSW1)",
            command=self._quick_generate_pilot_dataset,
            state=tk.NORMAL if self.simulator is not None else tk.DISABLED,
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(quick, text="Refresh All Views", command=self._refresh_all_views).pack(side=tk.LEFT)

        log_box = ttk.LabelFrame(self.tab_dashboard, text="System Event Log", padding=8)
        log_box.pack(fill=tk.BOTH, expand=True)
        self.dashboard_log = scrolledtext.ScrolledText(log_box, height=14, state=tk.DISABLED, font=("Consolas", 9))
        self.dashboard_log.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Serial Monitor
    def _build_serial_tab(self) -> None:
        ctrl = ttk.LabelFrame(self.tab_serial, text="USB VCOM / TSW1 Binary & Hex Transport", padding=10)
        ctrl.pack(fill=tk.X, pady=(0, 10))

        row1 = ttk.Frame(ctrl)
        row1.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(row1, text="COM Port:").pack(side=tk.LEFT)
        self.port_var = tk.StringVar(value=self.config.serial.port)
        self.port_combo = ttk.Combobox(row1, textvariable=self.port_var, width=16)
        self.port_combo.pack(side=tk.LEFT, padx=(4, 6))
        ttk.Button(row1, text="Refresh", command=self._refresh_ports).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(row1, text="Baud:").pack(side=tk.LEFT)
        self.baud_var = tk.StringVar(value=str(self.config.serial.baud_rate))
        ttk.Combobox(
            row1,
            textvariable=self.baud_var,
            values=["9600", "115200", "230400", "460800", "921600"],
            width=10,
            state="readonly",
        ).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(row1, text="Device ID").pack(side=tk.LEFT)
        device = self.config.expected_device
        self.device_var = tk.StringVar(value="" if device is None else str(device))
        ttk.Entry(row1, width=11, textvariable=self.device_var).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Button(row1, text="Connect COM", command=self._connect_serial).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row1, text="Disconnect", command=self._disconnect_serial).pack(side=tk.LEFT, padx=(0, 12))

        self.var_serial_stats = tk.StringVar(value="Session: Accepted=0 | Rejected=0")
        ttk.Label(row1, textvariable=self.var_serial_stats, style="Section.TLabel").pack(side=tk.RIGHT)

        row2 = ttk.Frame(ctrl)
        row2.pack(fill=tk.X)
        ttk.Label(row2, text="TSW1 capture").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(row2, text="Verify .bin / Hex File...", command=self._replay_tsw1_file).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            row2, text="Check Synthetic Verifier Fixtures", command=self._inject_test_burst,
            state=tk.NORMAL if self.simulator is not None else tk.DISABLED,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row2, text="Clear Monitor", command=self._clear_serial_monitor).pack(side=tk.RIGHT)

        metadata = ttk.Frame(ctrl)
        metadata.pack(fill=tk.X, pady=(6, 0))
        self.capture_metadata = {}
        for field, label in (
            ("run_id", "Run"), ("sensor_id", "Sensor"), ("socket_id", "Socket"),
            ("session_id", "Session"), ("reseat_id", "Reseat"),
        ):
            value = tk.StringVar()
            self.capture_metadata[field] = value
            ttk.Label(metadata, text=label).pack(side=tk.LEFT)
            ttk.Entry(metadata, width=12, textvariable=value).pack(side=tk.LEFT, padx=(4, 8))

        mon_box = ttk.LabelFrame(self.tab_serial, text="Live TSW1 Verification Log", padding=8)
        mon_box.pack(fill=tk.BOTH, expand=True)
        self.serial_log = scrolledtext.ScrolledText(mon_box, state=tk.DISABLED, font=("Consolas", 9))
        self.serial_log.tag_configure("accepted", foreground="#0D6E3F")
        self.serial_log.tag_configure("rejected", foreground="#B42318")
        self.serial_log.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ E1/E2 Trials
    def _build_trials_tab(self) -> None:
        cfg = ttk.LabelFrame(self.tab_trials, text="E1 (Fixed-Resistor Spoof) & E2 (Replay) Attack Automation", padding=10)
        cfg.pack(fill=tk.X, pady=(0, 10))

        self.var_e1_target = tk.StringVar(value="10")
        self.var_e2_target = tk.StringVar(value="10")
        self.var_interval = tk.StringVar(value="0.02")
        self.var_devices = tk.StringVar(value="1,2,3")
        self.var_sockets = tk.StringVar(value="S1,S2")
        self.var_schedule = tk.StringVar(value="e1_then_e2")
        self.var_seed = tk.StringVar(value="8200")

        grid = ttk.Frame(cfg)
        grid.pack(fill=tk.X)
        fields = [
            ("E1 Spoof Count:", self.var_e1_target, 0, 0),
            ("E2 Replay Count:", self.var_e2_target, 0, 2),
            ("Interval (sec):", self.var_interval, 0, 4),
            ("Device IDs (int):", self.var_devices, 1, 0),
            ("Sockets:", self.var_sockets, 1, 2),
            ("Seed:", self.var_seed, 1, 4),
        ]
        for label, var, r, c in fields:
            ttk.Label(grid, text=label).grid(row=r, column=c, sticky="w", padx=(0, 4), pady=4)
            ttk.Entry(grid, textvariable=var, width=16).grid(row=r, column=c + 1, sticky="w", padx=(0, 16), pady=4)

        ttk.Label(grid, text="Order:").grid(row=0, column=6, sticky="w", padx=(0, 4))
        ttk.Combobox(
            grid, textvariable=self.var_schedule, values=["e1_then_e2", "interleaved"], width=14, state="readonly"
        ).grid(row=0, column=7, sticky="w", pady=4)

        btns = ttk.Frame(cfg)
        btns.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(btns, text="Start Attack Run", command=self._start_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Pause", command=self._pause_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Resume", command=self._resume_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Stop", command=self._stop_trials).pack(side=tk.LEFT, padx=(0, 12))
        ttk.Button(btns, text="Recover Interrupted Run", command=self._recover_trials).pack(side=tk.LEFT)

        prog = ttk.LabelFrame(self.tab_trials, text="Progress & Attack Detection Summary", padding=10)
        prog.pack(fill=tk.X, pady=(0, 10))
        self.var_trial_status = tk.StringVar(value="Status: IDLE | Run ID: -")
        ttk.Label(prog, textvariable=self.var_trial_status, style="Section.TLabel").pack(anchor=tk.W, pady=(0, 6))

        self.e1_progress_var = tk.DoubleVar(value=0.0)
        self.e2_progress_var = tk.DoubleVar(value=0.0)
        self.var_e1_prog_lbl = tk.StringVar(value="E1: 0 / 0")
        self.var_e2_prog_lbl = tk.StringVar(value="E2: 0 / 0")

        f1 = ttk.Frame(prog)
        f1.pack(fill=tk.X, pady=3)
        ttk.Label(f1, textvariable=self.var_e1_prog_lbl, width=18).pack(side=tk.LEFT)
        ttk.Progressbar(f1, variable=self.e1_progress_var, maximum=100.0).pack(side=tk.LEFT, fill=tk.X, expand=True)

        f2 = ttk.Frame(prog)
        f2.pack(fill=tk.X, pady=3)
        ttk.Label(f2, textvariable=self.var_e2_prog_lbl, width=18).pack(side=tk.LEFT)
        ttk.Progressbar(f2, variable=self.e2_progress_var, maximum=100.0).pack(side=tk.LEFT, fill=tk.X, expand=True)

        sum_box = ttk.LabelFrame(self.tab_trials, text="E1/E2 Attack Detection Report", padding=8)
        sum_box.pack(fill=tk.BOTH, expand=True)
        self.trial_summary_text = scrolledtext.ScrolledText(sum_box, state=tk.DISABLED, font=("Consolas", 9))
        self.trial_summary_text.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Database
    def _build_database_tab(self) -> None:
        filt = ttk.LabelFrame(self.tab_database, text="Per-Run Search & CSV Export", padding=10)
        filt.pack(fill=tk.X, pady=(0, 8))

        self.db_run_var = tk.StringVar(value="ALL")
        self.db_event_var = tk.StringVar(value="ALL")
        self.db_socket_var = tk.StringVar(value="ALL")
        self.db_search_var = tk.StringVar()

        ttk.Label(filt, text="Run ID:").pack(side=tk.LEFT)
        self.db_run_combo = ttk.Combobox(filt, textvariable=self.db_run_var, width=22, state="readonly")
        self.db_run_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(filt, text="Event:").pack(side=tk.LEFT)
        ttk.Combobox(
            filt, textvariable=self.db_event_var, values=["ALL", "NORMAL", "ENROLL", "PILOT", "E1", "E2"], width=9, state="readonly"
        ).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(filt, text="Socket:").pack(side=tk.LEFT)
        self.db_socket_combo = ttk.Combobox(filt, textvariable=self.db_socket_var, width=9, state="readonly")
        self.db_socket_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(filt, text="Search:").pack(side=tk.LEFT)
        ttk.Entry(filt, textvariable=self.db_search_var, width=16).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Button(filt, text="Apply", command=self._refresh_database_tables).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(filt, text="Export Frames CSV", command=self._export_frames_csv).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(filt, text="Export Rejects CSV", command=self._export_rejects_csv).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(filt, text="Export Attempted CSV", command=self._export_attempted_csv).pack(side=tk.LEFT)

        sub_nb = ttk.Notebook(self.tab_database)
        sub_nb.pack(fill=tk.BOTH, expand=True)

        frames_tab = ttk.Frame(sub_nb)
        rejects_tab = ttk.Frame(sub_nb)
        attempted_tab = ttk.Frame(sub_nb)
        sub_nb.add(frames_tab, text="TSW1 Frames")
        sub_nb.add(rejects_tab, text="Tagged Rejects")
        sub_nb.add(attempted_tab, text="Attempted Windows")

        frame_cols = ("frame_id", "run_id", "sensor_id", "socket_id", "session_id", "reseat_id", "seq", "event_type", "baseline_mohm", "gain_mohm_per_mw", "tau_ms", "synthetic", "flags")
        self.frames_tree = ttk.Treeview(frames_tab, columns=frame_cols, show="headings")
        for col in frame_cols:
            self.frames_tree.heading(col, text=col)
            self.frames_tree.column(col, width=95, anchor=tk.W)
        self.frames_tree.pack(fill=tk.BOTH, expand=True)

        rej_cols = ("id", "run_id", "sensor_id", "socket_id", "trial_id", "event_type", "rejection_category", "rejection_reason", "received_timestamp")
        self.rejects_tree = ttk.Treeview(rejects_tab, columns=rej_cols, show="headings")
        for col in rej_cols:
            self.rejects_tree.heading(col, text=col)
            self.rejects_tree.column(col, width=130, anchor=tk.W)
        self.rejects_tree.pack(fill=tk.BOTH, expand=True)

        att_cols = ("id", "run_id", "sensor_id", "socket_id", "session_id", "reseat_id", "trial_id", "event_type", "expected_outcome", "actual_outcome", "ts_poor_fit", "ts_dropout")
        self.attempted_tree = ttk.Treeview(attempted_tab, columns=att_cols, show="headings")
        for col in att_cols:
            self.attempted_tree.heading(col, text=col)
            self.attempted_tree.column(col, width=100, anchor=tk.W)
        self.attempted_tree.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Pilot Gate & Variance
    def _build_analysis_tab(self) -> None:
        ctrl = ttk.LabelFrame(self.tab_analysis, text="Pilot Gate Filters & Evaluation", padding=10)
        ctrl.pack(fill=tk.X, pady=(0, 8))

        self.an_run_var = tk.StringVar(value="ALL")
        self.an_socket_var = tk.StringVar(value="ALL")
        self.an_sock_a_var = tk.StringVar(value="")
        self.an_sock_b_var = tk.StringVar(value="")
        self.an_include_synthetic_var = tk.BooleanVar(value=self.config.security.synthetic_mode)

        ttk.Label(ctrl, text="Run ID:").pack(side=tk.LEFT)
        self.an_run_combo = ttk.Combobox(ctrl, textvariable=self.an_run_var, width=20, state="readonly")
        self.an_run_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(ctrl, text="Socket Filter:").pack(side=tk.LEFT)
        self.an_socket_combo = ttk.Combobox(ctrl, textvariable=self.an_socket_var, width=8, state="readonly")
        self.an_socket_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(ctrl, text="Swap A:").pack(side=tk.LEFT)
        ttk.Entry(ctrl, textvariable=self.an_sock_a_var, width=6).pack(side=tk.LEFT, padx=(4, 6))
        ttk.Label(ctrl, text="Swap B:").pack(side=tk.LEFT)
        ttk.Entry(ctrl, textvariable=self.an_sock_b_var, width=6).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Checkbutton(
            ctrl,
            text="Include TS_SYNTHETIC (PC Sim Only)",
            variable=self.an_include_synthetic_var,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(ctrl, text="Evaluate Pilot Gate", command=self._run_pilot_analysis).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(ctrl, text="Export Report", command=self._export_analysis_report).pack(side=tk.LEFT)

        self.var_analysis_headline = tk.StringVar(value="PILOT GATE: Not yet evaluated.")
        ttk.Label(self.tab_analysis, textvariable=self.var_analysis_headline, style="Section.TLabel").pack(anchor=tk.W, pady=(0, 6))

        paned = ttk.PanedWindow(self.tab_analysis, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)

        tables_nb = ttk.Notebook(paned)
        paned.add(tables_nb, weight=1)

        b_frame = ttk.Frame(tables_nb)
        tables_nb.add(b_frame, text="Between vs Within (3 Features)")
        b_cols = ("feature", "overall_mean", "between_sd", "within_sd", "ratio", "gate_check")
        self.between_tree = ttk.Treeview(b_frame, columns=b_cols, show="headings", height=6)
        for c in b_cols:
            self.between_tree.heading(c, text=c)
            self.between_tree.column(c, width=160, anchor=tk.W)
        self.between_tree.pack(fill=tk.BOTH, expand=True)

        w_frame = ttk.Frame(tables_nb)
        tables_nb.add(w_frame, text="Within-Sensor & Reseating")
        w_cols = ("sensor_id", "valid_cycles", "reseat_count", "baseline_mean", "baseline_within_sd", "gain_within_sd", "tau_within_sd")
        self.within_tree = ttk.Treeview(w_frame, columns=w_cols, show="headings", height=6)
        for c in w_cols:
            self.within_tree.heading(c, text=c)
            self.within_tree.column(c, width=140, anchor=tk.W)
        self.within_tree.pack(fill=tk.BOTH, expand=True)

        q_frame = ttk.Frame(tables_nb)
        tables_nb.add(q_frame, text="Dropout & Poor-Fit")
        q_cols = ("sensor_id", "attempted", "valid", "poor_fit", "dropout", "other_rejects", "poor_fit_rate", "dropout_rate")
        self.quality_tree = ttk.Treeview(q_frame, columns=q_cols, show="headings", height=6)
        for c in q_cols:
            self.quality_tree.heading(c, text=c)
            self.quality_tree.column(c, width=120, anchor=tk.W)
        self.quality_tree.pack(fill=tk.BOTH, expand=True)

        s_frame = ttk.Frame(tables_nb)
        tables_nb.add(s_frame, text="Socket-Swap")
        s_cols = ("sensor_id", "socket_a", "socket_b", "n_a", "n_b", "mean_a", "mean_b", "paired_diff")
        self.swap_tree = ttk.Treeview(s_frame, columns=s_cols, show="headings", height=6)
        for c in s_cols:
            self.swap_tree.heading(c, text=c)
            self.swap_tree.column(c, width=120, anchor=tk.W)
        self.swap_tree.pack(fill=tk.BOTH, expand=True)

        r_frame = ttk.Frame(tables_nb)
        tables_nb.add(r_frame, text="Markdown Pilot Gate Report")
        self.analysis_report_text = scrolledtext.ScrolledText(r_frame, state=tk.DISABLED, font=("Consolas", 9))
        self.analysis_report_text.pack(fill=tk.BOTH, expand=True)

        chart_frame = ttk.LabelFrame(paned, text="Between vs Within Spread & Socket-Swap Charts", padding=6)
        paned.add(chart_frame, weight=1)
        self.figure = Figure(figsize=(10, 3.2), dpi=100)
        self.ax_between = self.figure.add_subplot(121)
        self.ax_swap = self.figure.add_subplot(122)
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._draw_empty_charts()

    # ------------------------------------------------------------------ Actions
    def _append_dashboard_log(self, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.dashboard_log.configure(state=tk.NORMAL)
        self.dashboard_log.insert(tk.END, f"[{stamp}] {text}\n")
        self.dashboard_log.see(tk.END)
        self.dashboard_log.configure(state=tk.DISABLED)

    def _append_serial_line(self, res: VerificationResult) -> None:
        self.serial_log.configure(state=tk.NORMAL)
        if res.accepted:
            line = (
                f"[ACCEPTED] run={res.run_id} dev={res.device_id} boot={res.boot_id} seq={res.seq} "
                f"base={res.baseline_mohm}mOhm gain={res.gain_mohm_per_mw} tau={res.tau_ms}ms "
                f"flags={','.join(res.flags)}\n"
            )
            tag = "accepted"
        else:
            line = (
                f"[REJECTED:{res.rejection_category}] run={res.run_id} dev={res.device_id} "
                f"reason={res.rejection_reason}\n"
            )
            tag = "rejected"
        alarm = "unknown" if res.capture_alarm is None else ("active" if res.capture_alarm else "clear")
        details = f"  tag verified={res.crypto_verified}, signed capture alarm={alarm}\n"
        self.serial_log.insert(tk.END, line.rstrip("\n") + details, tag)
        line_count = int(self.serial_log.index("end-1c").split(".")[0])
        if line_count > 500:
            self.serial_log.delete("1.0", f"{line_count - 500}.0")
        self.serial_log.see(tk.END)
        self.serial_log.configure(state=tk.DISABLED)

    def _refresh_ports(self) -> None:
        ports = list_serial_ports()
        self.port_combo["values"] = ports
        if ports and not self.port_var.get():
            self.port_var.set(ports[0])

    def _refresh_dashboard_counts(self) -> None:
        run_filter = None if self.current_run_id in ("", "-") else self.current_run_id
        summary = self.db.get_run_summary(run_id=run_filter)
        self.var_accepted_count.set(str(summary["accepted"]))
        self.var_rejected_count.set(str(summary["rejected"]))
        self.var_e1_count.set(str(summary["E1"]))
        self.var_e2_count.set(str(summary["E2"]))
        self.var_current_run.set(self.current_run_id)

        rstats = self.receiver.get_stats()
        if rstats["connected"]:
            self.var_receiver_status.set(f"CONNECTED ({rstats['source_label']})")
        elif rstats["running"]:
            self.var_receiver_status.set(f"RUNNING ({rstats['source_label']})")
        else:
            self.var_receiver_status.set("IDLE (TSW1 Ready)")

        self.var_serial_stats.set(
            f"Session: Accepted={rstats['accepted_count']} | Rejected={rstats['rejected_count']} "
            f"(Auth={rstats['auth_failure_count']}, Replay={rstats['replay_failure_count']}, "
            f"Fresh={rstats['freshness_failure_count']})"
        )

    def _refresh_filter_options(self) -> None:
        runs = ["ALL"] + sorted(
            set(self.db.get_distinct_values("run_id", "attempted_windows"))
            | set(self.db.get_distinct_values("run_id", "frames"))
        )
        sockets = ["ALL"] + self.db.get_distinct_values("socket_id", "attempted_windows")
        self.db_run_combo["values"] = runs
        self.db_socket_combo["values"] = sockets
        self.an_run_combo["values"] = runs
        self.an_socket_combo["values"] = sockets

    def _refresh_all_views(self) -> None:
        self._refresh_dashboard_counts()
        self._refresh_filter_options()
        self._refresh_database_tables()

    def _capture_input(self) -> tuple[int, VerificationContext]:
        device = int(self.device_var.get())
        if not 0 <= device <= 0xFFFFFFFF:
            raise ValueError("Device ID must be an unsigned 32-bit integer")
        metadata = {field: value.get().strip() for field, value in self.capture_metadata.items()}
        return device, VerificationContext(**{field: value for field, value in metadata.items() if value})

    def _connect_serial(self) -> None:
        port = self.port_var.get().strip()
        if not port:
            messagebox.showwarning("No COM Port", "Select or enter a COM port, or use Simulated TSW1 Input.")
            return
        try:
            device, context = self._capture_input()
        except ValueError:
            messagebox.showwarning("Device ID required", "Enter the expected unsigned 32-bit device ID.")
            return
        baud = int(self.baud_var.get())
        self.receiver.start_serial_background(
            port=port, baud_rate=baud, expected_device=device, context=context,
        )
        self._append_dashboard_log(f"Started USB VCOM receiver on {port} @ {baud}")

    def _disconnect_serial(self) -> None:
        self.receiver.stop()
        self._append_dashboard_log("Serial receiver disconnected.")
        self._refresh_dashboard_counts()

    def _clear_serial_monitor(self) -> None:
        self.serial_log.configure(state=tk.NORMAL)
        self.serial_log.delete("1.0", tk.END)
        self.serial_log.configure(state=tk.DISABLED)

    def _replay_tsw1_file(self) -> None:
        path = filedialog.askopenfilename(
            initialdir=str(self.config.paths.data_dir),
            title="Select TSW1 Binary or Hex/Base64 File",
            filetypes=[("TSW1 Binary / Hex", "*.bin *.hex *.txt *.log"), ("All Files", "*.*")],
        )
        if not path:
            return
        self._append_dashboard_log(f"Verifying TSW1 file {Path(path).name}")
        try:
            device, context = self._capture_input()
        except ValueError:
            messagebox.showwarning("Device ID required", "Enter the expected unsigned 32-bit device ID.")
            return
        self.receiver.start_file_background(
            path, expected_device=device, context=context, delay_seconds=0.01,
        )

    def _inject_test_burst(self) -> None:
        run_id = f"BURST-{datetime.now(timezone.utc).strftime('%H%M%S')}"
        self.current_run_id = run_id

        def _worker() -> None:
            prof = DEFAULT_PILOT_SENSORS[0]
            prev = self.verifier._read_freshness_row(prof.device_id, True)
            seq = (prev[1] + 1) if prev else 1
            boot = prev[0] if prev else 1
            pairs = self.simulator.synthesize_drive_adc_pairs(
                prof.baseline_ohm, prof.gain_ohm_per_mw, prof.tau_s, seed=8200 + seq
            )
            good = self.simulator.build_signed_frame(
                device=prof.device_id, boot=boot, seq=seq, challenge=seq, pairs=pairs, synthetic=True
            )
            bad_hmac = bytearray(good)
            bad_hmac[-1] ^= 0xFF
            ctx_ok = VerificationContext(run_id=run_id, sensor_id=prof.sensor_id, socket_id="S1", trial_id="BURST-1", expected_challenge=seq)
            ctx_bad = VerificationContext(run_id=run_id, sensor_id=prof.sensor_id, socket_id="S1", trial_id="BURST-2", expected_outcome="REJECT")
            ctx_rep = VerificationContext(run_id=run_id, sensor_id=prof.sensor_id, socket_id="S1", trial_id="BURST-3", expected_outcome="REJECT")
            self.receiver.process_frame_bytes(good, expected_device=prof.device_id, synthetic=True, context=ctx_ok)
            self.receiver.process_frame_bytes(bytes(bad_hmac), expected_device=prof.device_id, synthetic=True, context=ctx_bad)
            self.receiver.process_frame_bytes(good, expected_device=prof.device_id, synthetic=True, context=ctx_rep)
            self._ui_queue.put(("refresh", None))

        threading.Thread(target=_worker, daemon=True).start()
        self._append_dashboard_log(f"Injected signed + bad-HMAC + replay TSW1 burst for {run_id}.")

    def _quick_generate_pilot_dataset(self) -> None:
        run_id = f"PILOT-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        self.current_run_id = run_id

        def _worker() -> None:
            rng = random.Random(8200)
            for sensor in DEFAULT_PILOT_SENSORS:
                prev = self.verifier._read_freshness_row(sensor.device_id, True)
                boot = prev[0] if prev else 1
                seq = (prev[1] + 1) if prev else 1
                for cycle in range(1, 21):
                    session = "SESSION-1" if cycle <= 10 else "SESSION-2"
                    reseat = "RESEAT-1" if cycle <= 10 else "RESEAT-2"
                    socket = "S1" if cycle % 2 == 1 else "S2"
                    reseat_shift = 0.0 if reseat == "RESEAT-1" else 1.5
                    socket_shift = 0.0 if socket == "S1" else 2.2
                    dropout_idx = 32 if (sensor.device_id == 2 and cycle == 15) else None
                    pairs = self.simulator.synthesize_drive_adc_pairs(
                        sensor.baseline_ohm + reseat_shift + socket_shift,
                        sensor.gain_ohm_per_mw,
                        sensor.tau_s,
                        seed=8200 + sensor.device_id * 100 + cycle,
                        jitter=0.35,
                        dropout_index=dropout_idx,
                    )
                    frame = self.simulator.build_signed_frame(
                        device=sensor.device_id,
                        boot=boot,
                        seq=seq,
                        challenge=seq,
                        pairs=pairs,
                        synthetic=True,
                    )
                    ctx = VerificationContext(
                        run_id=run_id,
                        sensor_id=sensor.sensor_id,
                        socket_id=socket,
                        session_id=session,
                        reseat_id=reseat,
                        cycle_id=cycle,
                        trial_id=f"{sensor.sensor_id}-C{cycle:02d}",
                        event_type="PILOT",
                        expected_outcome="ACCEPT",
                        expected_challenge=seq,
                    )
                    self.receiver.process_frame_bytes(
                        frame, expected_device=sensor.device_id, synthetic=True, context=ctx
                    )
                    seq += 1
                    rng.random()
            self._ui_queue.put(("status", f"Generated 3-sensor x 20-cycle pilot dataset {run_id}."))
            self._ui_queue.put(("refresh", None))

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------ Trials
    def _parse_trial_config(self) -> TrialConfig:
        e1 = int(self.var_e1_target.get().strip())
        e2 = int(self.var_e2_target.get().strip())
        interval = float(self.var_interval.get().strip())
        devices = [int(d.strip()) for d in self.var_devices.get().split(",") if d.strip()]
        sockets = [s.strip() for s in self.var_sockets.get().split(",") if s.strip()]
        seed_raw = self.var_seed.get().strip()
        seed = int(seed_raw) if seed_raw else None
        return TrialConfig(
            e1_count=e1,
            e2_count=e2,
            interval_seconds=interval,
            devices=devices,
            sockets=sockets,
            schedule_mode=self.var_schedule.get(),
            seed=seed,
            synthetic=self.config.security.synthetic_mode,
        )

    def _start_trials(self) -> None:
        try:
            cfg = self._parse_trial_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Trial Configuration", str(exc))
            return
        if self.trial_runner is not None and self.trial_runner.get_progress()["status"] == "RUNNING":
            messagebox.showinfo("Run Active", "Stop the current attack run before starting a new one.")
            return
        self.trial_runner = UnattendedTrialRunner(
            db=self.db,
            receiver=self.receiver,
            config=cfg,
            simulator=self.simulator,
            on_progress=lambda p: self._ui_queue.put(("trial_progress", p)),
            on_complete=lambda s: self._ui_queue.put(("trial_complete", s)),
        )
        self.current_run_id = self.trial_runner.state.run_id
        self.trial_runner.start(blocking=False)
        self._append_dashboard_log(f"Started E1/E2 attack run {self.current_run_id}.")

    def _pause_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.pause()

    def _resume_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.resume(blocking=False)

    def _stop_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.stop()
            self._refresh_all_views()

    def _recover_trials(self) -> None:
        recovered = UnattendedTrialRunner.recover(
            db=self.db,
            receiver=self.receiver,
            simulator=self.simulator,
            on_progress=lambda p: self._ui_queue.put(("trial_progress", p)),
            on_complete=lambda s: self._ui_queue.put(("trial_complete", s)),
        )
        if recovered is None:
            messagebox.showinfo("Recovery", "No interrupted or paused attack runs found.")
            return
        self.trial_runner = recovered
        self.current_run_id = recovered.state.run_id
        self._update_trial_progress_ui(recovered.get_progress())
        self._append_dashboard_log(f"Recovered attack run {self.current_run_id}; click Resume to continue.")

    def _update_trial_progress_ui(self, p: Dict[str, Any]) -> None:
        self.current_run_id = p["run_id"]
        self.var_trial_status.set(f"Status: {p['status']} | Run ID: {p['run_id']}")
        e1_pct = (100.0 * p["e1_completed"] / p["e1_target"]) if p["e1_target"] > 0 else 100.0
        e2_pct = (100.0 * p["e2_completed"] / p["e2_target"]) if p["e2_target"] > 0 else 100.0
        self.e1_progress_var.set(e1_pct)
        self.e2_progress_var.set(e2_pct)
        self.var_e1_prog_lbl.set(f"E1: {p['e1_completed']} / {p['e1_target']}")
        self.var_e2_prog_lbl.set(f"E2: {p['e2_completed']} / {p['e2_target']}")
        self._refresh_dashboard_counts()

    # ------------------------------------------------------------------ Database
    def _refresh_database_tables(self) -> None:
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        event_type = None if self.db_event_var.get() in ("", "ALL") else self.db_event_var.get()
        socket_id = None if self.db_socket_var.get() in ("", "ALL") else self.db_socket_var.get()
        search = self.db_search_var.get().strip() or None

        frames = self.db.query_frames(
            run_id=run_id, event_type=event_type, socket_id=socket_id, search=search, limit=400, order_desc=True
        )
        rejects = self.db.query_rejects(
            run_id=run_id, event_type=event_type, search=search, limit=400, order_desc=True
        )
        attempted = self.db.query_attempted_windows(
            run_id=run_id, event_type=event_type, socket_id=socket_id, order_desc=True
        )[:400]

        self.frames_tree.delete(*self.frames_tree.get_children())
        for r in frames:
            self.frames_tree.insert(
                "",
                tk.END,
                values=(
                    r["frame_id"], r["run_id"], r["sensor_id"], r["socket_id"],
                    r["session_id"], r["reseat_id"], r["seq"], r["event_type"],
                    r["baseline_mohm"], r["gain_mohm_per_mw"], r["tau_ms"],
                    r["synthetic"], r["flags"],
                ),
            )

        self.rejects_tree.delete(*self.rejects_tree.get_children())
        for r in rejects:
            self.rejects_tree.insert(
                "",
                tk.END,
                values=(
                    r["id"], r["run_id"], r["sensor_id"], r["socket_id"], r["trial_id"],
                    r["event_type"], r["rejection_category"], r["rejection_reason"], r["received_timestamp"],
                ),
            )

        self.attempted_tree.delete(*self.attempted_tree.get_children())
        for r in attempted:
            self.attempted_tree.insert(
                "",
                tk.END,
                values=(
                    r["id"], r["run_id"], r["sensor_id"], r["socket_id"], r["session_id"],
                    r["reseat_id"], r["trial_id"], r["event_type"], r["expected_outcome"],
                    r["actual_outcome"], r["ts_poor_fit"], r["ts_dropout"],
                ),
            )

    def _export_frames_csv(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.exports_dir / f"frames_{stamp}.csv"
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        n = self.db.export_frames_csv(dest, run_id=run_id)
        messagebox.showinfo("CSV Export", f"Exported {n} frames to:\n{dest}")

    def _export_rejects_csv(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.exports_dir / f"rejects_{stamp}.csv"
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        n = self.db.export_rejects_csv(dest, run_id=run_id)
        messagebox.showinfo("CSV Export", f"Exported {n} rejects to:\n{dest}")

    def _export_attempted_csv(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.exports_dir / f"attempted_{stamp}.csv"
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        n = self.db.export_attempted_windows_csv(dest, run_id=run_id)
        messagebox.showinfo("CSV Export", f"Exported {n} attempted windows to:\n{dest}")

    # ------------------------------------------------------------------ Analysis
    def _run_pilot_analysis(self) -> None:
        run_id = None if self.an_run_var.get() in ("", "ALL") else self.an_run_var.get()
        socket_id = None if self.an_socket_var.get() in ("", "ALL") else self.an_socket_var.get()
        sock_a = self.an_sock_a_var.get().strip() or None
        sock_b = self.an_sock_b_var.get().strip() or None
        include_syn = bool(self.an_include_synthetic_var.get())

        def _worker() -> None:
            report = self.analyzer.evaluate_pilot_gate(
                run_id=run_id,
                socket_id=socket_id,
                socket_a=sock_a,
                socket_b=sock_b,
                include_synthetic=include_syn,
            )
            self._ui_queue.put(("analysis_done", report))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_analysis_report(self, report: Dict[str, Any]) -> None:
        self._last_report = report
        fmt = PilotVarianceAnalyzer._fmt
        c5 = report["checks"]["check_5_between_vs_within_spread"]["features"]
        sw = report["checks"]["check_socket_swap"]
        self.var_analysis_headline.set(
            f"PILOT GATE: {report['pilot_gate_decision']} | Origin={report['origin_mode']} | "
            f"Sensors={report['checks']['check_1_sensor_count']['observed_count']} | "
            f"MinCycles={report['checks']['check_2_cycle_count']['min_cycles_observed']} | "
            f"SocketSwap={sw['status']}"
        )

        self.between_tree.delete(*self.between_tree.get_children())
        for feat in THERMAL_FEATURES:
            fd = report["between_sensor"]["features"][feat]
            self.between_tree.insert(
                "",
                tk.END,
                values=(
                    feat,
                    fmt(fd["overall_mean"], 2),
                    fmt(fd["between_sensor_std"], 3),
                    fmt(fd["within_sensor_std"], 3),
                    fmt(fd["between_to_within_ratio"], 3),
                    c5[feat]["status"],
                ),
            )

        self.within_tree.delete(*self.within_tree.get_children())
        for s in report["within_sensor"]["sensors"]:
            self.within_tree.insert(
                "",
                tk.END,
                values=(
                    s["sensor_id"],
                    s["valid_cycles"],
                    s["reseat_count"],
                    fmt(s["features"]["baseline_mohm"]["mean"], 2),
                    fmt(s["features"]["baseline_mohm"]["within_sensor_std"], 3),
                    fmt(s["features"]["gain_mohm_per_mw"]["within_sensor_std"], 3),
                    fmt(s["features"]["tau_ms"]["within_sensor_std"], 3),
                ),
            )

        self.quality_tree.delete(*self.quality_tree.get_children())
        for ps in report["quality"]["per_sensor"]:
            self.quality_tree.insert(
                "",
                tk.END,
                values=(
                    ps["sensor_id"],
                    ps["attempted_windows"],
                    ps["valid_windows"],
                    ps["ts_poor_fit_count"],
                    ps["ts_dropout_count"],
                    ps["other_rejection_count"],
                    fmt(ps["poor_fit_rate"], 4),
                    fmt(ps["dropout_rate"], 4),
                ),
            )

        self.swap_tree.delete(*self.swap_tree.get_children())
        for p in report["between_socket_swap"]["descriptive"]["pairs"]:
            self.swap_tree.insert(
                "",
                tk.END,
                values=(
                    p["sensor_id"], p["socket_a"], p["socket_b"],
                    p["n_a"], p["n_b"], fmt(p["mean_a"], 2), fmt(p["mean_b"], 2), fmt(p["paired_difference"], 3),
                ),
            )

        md = PilotVarianceAnalyzer.format_pilot_gate_report(report)
        self.analysis_report_text.configure(state=tk.NORMAL)
        self.analysis_report_text.delete("1.0", tk.END)
        self.analysis_report_text.insert(tk.END, md)
        self.analysis_report_text.configure(state=tk.DISABLED)
        self._update_charts(report)

    def _draw_empty_charts(self) -> None:
        self.ax_between.clear()
        self.ax_between.set_title("Between / Within Spread Ratio (3 Features)")
        self.ax_between.text(0.5, 0.5, "Evaluate Pilot Gate to view", ha="center", va="center")
        self.ax_swap.clear()
        self.ax_swap.set_title("Socket-Swap Paired Differences")
        self.ax_swap.text(0.5, 0.5, "Evaluate Pilot Gate to view", ha="center", va="center")
        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _update_charts(self, report: Dict[str, Any]) -> None:
        self.ax_between.clear()
        ratios = []
        labels = []
        for feat in THERMAL_FEATURES:
            r = report["between_sensor"]["features"][feat]["between_to_within_ratio"]
            labels.append(feat.replace("_mohm", "").replace("_per_mw", ""))
            ratios.append(r if r is not None else 0.0)
        if any(ratios):
            colors = ["#0D9488" if x > 1.0 else "#E11D48" for x in ratios]
            self.ax_between.bar(labels, ratios, color=colors, alpha=0.85)
            self.ax_between.axhline(1.0, color="#111111", linestyle="--", linewidth=1.0)
            self.ax_between.set_ylabel("Between SD / Within SD")
            self.ax_between.set_title("Between-to-Within Spread Ratio (>1 required)")
            self.ax_between.grid(axis="y", alpha=0.3)
        else:
            self.ax_between.text(0.5, 0.5, "Insufficient spread data", ha="center", va="center")

        self.ax_swap.clear()
        pairs = report["between_socket_swap"]["descriptive"]["pairs"]
        if pairs:
            devs = [p["sensor_id"] for p in pairs]
            diffs = [p["paired_difference"] for p in pairs]
            colors = ["#3B7DDD" if d >= 0 else "#E11D48" for d in diffs]
            self.ax_swap.bar(devs, diffs, color=colors, alpha=0.85)
            self.ax_swap.axhline(0.0, color="#333333", linewidth=1.0, linestyle="--")
            self.ax_swap.set_ylabel(report["between_socket_swap"]["difference_convention"])
            self.ax_swap.set_title("Socket-Swap Paired Differences (baseline_mohm)")
            self.ax_swap.grid(axis="y", alpha=0.3)
        else:
            self.ax_swap.text(0.5, 0.5, "No paired socket-swap data", ha="center", va="center")

        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _export_analysis_report(self) -> None:
        run_id = None if self.an_run_var.get() in ("", "ALL") else self.an_run_var.get()
        socket_id = None if self.an_socket_var.get() in ("", "ALL") else self.an_socket_var.get()
        sock_a = self.an_sock_a_var.get().strip() or None
        sock_b = self.an_sock_b_var.get().strip() or None
        include_syn = bool(self.an_include_synthetic_var.get())

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.reports_dir / f"pilot_gate_{stamp}.md"
        md_path, json_path, report = self.analyzer.export_report(
            dest,
            run_id=run_id,
            socket_id=socket_id,
            socket_a=sock_a,
            socket_b=sock_b,
            include_synthetic=include_syn,
        )
        self._apply_analysis_report(report)
        messagebox.showinfo("Report Exported", f"Saved Pilot Gate report:\n{md_path}\n{json_path}")

    # ------------------------------------------------------------------ Queue polling & teardown
    def _poll_ui_queue(self) -> None:
        processed = 0
        while processed < 100:
            try:
                kind, payload = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            processed += 1

            if kind == "frame":
                res: VerificationResult = payload
                self.current_run_id = res.run_id
                self._append_serial_line(res)
                self._refresh_dashboard_counts()
            elif kind == "status":
                self._append_dashboard_log(str(payload))
                self._refresh_dashboard_counts()
            elif kind == "trial_progress":
                self._update_trial_progress_ui(payload)
            elif kind == "trial_complete":
                summary = payload
                text = UnattendedTrialRunner.format_completion_summary(summary)
                self.trial_summary_text.configure(state=tk.NORMAL)
                self.trial_summary_text.delete("1.0", tk.END)
                self.trial_summary_text.insert(tk.END, text + "\n")
                self.trial_summary_text.configure(state=tk.DISABLED)
                self._append_dashboard_log(f"Completed attack run {summary['run_id']}.")
                self._refresh_all_views()
            elif kind == "refresh":
                self._refresh_all_views()
            elif kind == "analysis_done":
                self._apply_analysis_report(payload)

        self.root.after(150, self._poll_ui_queue)

    def on_close(self) -> None:
        """Stop background workers, close simulator resources, and close SQLite cleanly."""
        try:
            if self.trial_runner is not None:
                self.trial_runner.stop(timeout=1.5)
            self.receiver.stop(timeout=1.5)
            if self.simulator is not None:
                self.simulator.close(timeout=1.5)
        finally:
            self.db.close()
            self.root.destroy()


def launch_dashboard(config: Optional[AppConfig] = None) -> None:
    """Create and run the Tkinter desktop dashboard."""
    root = tk.Tk()
    VDashboardApp(root, config=config)
    root.mainloop()

"""Tkinter desktop dashboard for V (NO BOARD) serial receiver, automation, DB, and variance analysis."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Dict, List, Optional

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from config import AppConfig, ProtocolConfig, SerialConfig
from database import DatabaseManager
from pilot_variance import PilotVarianceAnalyzer
from protocol import FrameProtocol
from serial_receiver import SerialFrameReceiver, list_serial_ports
from simulator import MeasurementSimulator, SimulationConfig
from unattended_trials import TrialConfig, UnattendedTrialRunner
from verifier import FrameVerifier, VerificationResult


class VDashboardApp:
    """Main Tkinter desktop application."""

    def __init__(self, root: tk.Tk, config: Optional[AppConfig] = None) -> None:
        self.root = root
        self.config = config or AppConfig()
        self.config.paths.ensure_directories()

        self.root.title("V (NO BOARD) — Serial Receiver, Trial Automation & Pilot Variance")
        self.root.geometry("1280x840")
        self.root.minsize(1040, 700)

        self.db = DatabaseManager(self.config.paths.db_path)
        self.protocol = FrameProtocol(self.config.protocol)
        self.verifier = FrameVerifier(self.db, self.protocol)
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
        style.configure("CardTitle.TLabel", font=("Segoe UI", 9, "bold"), foreground="#555555")
        style.configure("CardValue.TLabel", font=("Segoe UI", 18, "bold"), foreground="#1A2B4C")
        style.configure("Header.TLabel", font=("Segoe UI", 13, "bold"), foreground="#1A2B4C")
        style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"), foreground="#243B55")

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(12, 8))
        header.pack(fill=tk.X)
        ttk.Label(
            header,
            text="V (NO BOARD) — Serial Frame Receiver, Automated E1/E2 Logger & Pilot Variance",
            style="Header.TLabel",
        ).pack(side=tk.LEFT)
        self.db_path_var = tk.StringVar(value=f"DB: {self.config.paths.db_path.name}")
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
        self.notebook.add(self.tab_trials, text="Trial Automation")
        self.notebook.add(self.tab_database, text="Database")
        self.notebook.add(self.tab_analysis, text="Pilot Analysis")

        self._build_dashboard_tab()
        self._build_serial_tab()
        self._build_trials_tab()
        self._build_database_tab()
        self._build_analysis_tab()

    # ------------------------------------------------------------------ Dashboard
    def _build_dashboard_tab(self) -> None:
        cards_frame = ttk.Frame(self.tab_dashboard)
        cards_frame.pack(fill=tk.X, pady=(0, 12))
        for col in range(3):
            cards_frame.columnconfigure(col, weight=1)

        self.var_receiver_status = tk.StringVar(value="IDLE (No Board)")
        self.var_current_run = tk.StringVar(value="-")
        self.var_e1_count = tk.StringVar(value="0")
        self.var_e2_count = tk.StringVar(value="0")
        self.var_accepted_count = tk.StringVar(value="0")
        self.var_rejected_count = tk.StringVar(value="0")

        cards = [
            ("Receiver Status", self.var_receiver_status, 0, 0),
            ("Current Run ID", self.var_current_run, 0, 1),
            ("Accepted Frames (DB)", self.var_accepted_count, 0, 2),
            ("E1 Count (DB)", self.var_e1_count, 1, 0),
            ("E2 Count (DB)", self.var_e2_count, 1, 1),
            ("Rejected Frames (DB)", self.var_rejected_count, 1, 2),
        ]
        for title, var, r, c in cards:
            card = ttk.LabelFrame(cards_frame, text=title, padding=12)
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            ttk.Label(card, textvariable=var, style="CardValue.TLabel").pack(anchor=tk.W)

        quick = ttk.LabelFrame(self.tab_dashboard, text="Quick No-Board Actions", padding=10)
        quick.pack(fill=tk.X, pady=(0, 12))
        ttk.Button(
            quick,
            text="Generate Sample Pilot Dataset -> Receiver -> DB",
            command=self._quick_generate_pilot_dataset,
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            quick,
            text="Refresh Counts & Tables",
            command=self._refresh_all_views,
        ).pack(side=tk.LEFT, padx=(0, 8))

        log_box = ttk.LabelFrame(self.tab_dashboard, text="System Event Log", padding=8)
        log_box.pack(fill=tk.BOTH, expand=True)
        self.dashboard_log = scrolledtext.ScrolledText(log_box, height=14, state=tk.DISABLED, font=("Consolas", 9))
        self.dashboard_log.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Serial Monitor
    def _build_serial_tab(self) -> None:
        ctrl = ttk.LabelFrame(self.tab_serial, text="Serial / Simulated Input Controls", padding=10)
        ctrl.pack(fill=tk.X, pady=(0, 10))

        row1 = ttk.Frame(ctrl)
        row1.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(row1, text="COM Port:").pack(side=tk.LEFT)
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(row1, textvariable=self.port_var, width=16)
        self.port_combo.pack(side=tk.LEFT, padx=(4, 6))
        ttk.Button(row1, text="Refresh", command=self._refresh_ports).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(row1, text="Baud Rate:").pack(side=tk.LEFT)
        self.baud_var = tk.StringVar(value=str(self.config.serial.baud_rate))
        self.baud_combo = ttk.Combobox(
            row1,
            textvariable=self.baud_var,
            values=["9600", "19200", "38400", "57600", "115200", "230400", "460800"],
            width=10,
            state="readonly",
        )
        self.baud_combo.pack(side=tk.LEFT, padx=(4, 12))

        self.btn_connect = ttk.Button(row1, text="Connect COM", command=self._connect_serial)
        self.btn_connect.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_disconnect = ttk.Button(row1, text="Disconnect", command=self._disconnect_serial)
        self.btn_disconnect.pack(side=tk.LEFT, padx=(0, 16))

        self.var_serial_stats = tk.StringVar(value="Session: Accepted=0 | Rejected=0")
        ttk.Label(row1, textvariable=self.var_serial_stats, style="Section.TLabel").pack(side=tk.RIGHT)

        row2 = ttk.Frame(ctrl)
        row2.pack(fill=tk.X)
        ttk.Label(row2, text="Simulated Data Mode:").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(row2, text="Replay JSONL File...", command=self._replay_jsonl_file).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            row2,
            text="Inject Sample Valid + Malformed + Duplicate Frames",
            command=self._inject_test_burst,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row2, text="Clear Monitor", command=self._clear_serial_monitor).pack(side=tk.RIGHT)

        mon_box = ttk.LabelFrame(self.tab_serial, text="Live Received Frames", padding=8)
        mon_box.pack(fill=tk.BOTH, expand=True)
        self.serial_log = scrolledtext.ScrolledText(mon_box, state=tk.DISABLED, font=("Consolas", 9))
        self.serial_log.tag_configure("accepted", foreground="#0D6E3F")
        self.serial_log.tag_configure("rejected", foreground="#B42318")
        self.serial_log.tag_configure("info", foreground="#344054")
        self.serial_log.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Trial Automation
    def _build_trials_tab(self) -> None:
        cfg = ttk.LabelFrame(self.tab_trials, text="Unattended E1 / E2 Trial Configuration", padding=10)
        cfg.pack(fill=tk.X, pady=(0, 10))

        self.var_e1_target = tk.StringVar(value="15")
        self.var_e2_target = tk.StringVar(value="15")
        self.var_interval = tk.StringVar(value="0.05")
        self.var_devices = tk.StringVar(value="D1,D2,D3")
        self.var_sockets = tk.StringVar(value="S1,S2")
        self.var_schedule = tk.StringVar(value="e1_then_e2")
        self.var_seed = tk.StringVar(value="42")

        grid = ttk.Frame(cfg)
        grid.pack(fill=tk.X)
        fields = [
            ("E1 Target Count:", self.var_e1_target, 0, 0),
            ("E2 Target Count:", self.var_e2_target, 0, 2),
            ("Interval (sec):", self.var_interval, 0, 4),
            ("Devices (comma):", self.var_devices, 1, 0),
            ("Sockets (comma):", self.var_sockets, 1, 2),
            ("Seed:", self.var_seed, 1, 4),
        ]
        for label, var, r, c in fields:
            ttk.Label(grid, text=label).grid(row=r, column=c, sticky="w", padx=(0, 4), pady=4)
            ttk.Entry(grid, textvariable=var, width=16).grid(row=r, column=c + 1, sticky="w", padx=(0, 16), pady=4)

        ttk.Label(grid, text="Order:").grid(row=0, column=6, sticky="w", padx=(0, 4))
        ttk.Combobox(
            grid,
            textvariable=self.var_schedule,
            values=["e1_then_e2", "interleaved"],
            width=14,
            state="readonly",
        ).grid(row=0, column=7, sticky="w", pady=4)

        btns = ttk.Frame(cfg)
        btns.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(btns, text="Start New Run", command=self._start_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Pause", command=self._pause_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Resume", command=self._resume_trials).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Stop", command=self._stop_trials).pack(side=tk.LEFT, padx=(0, 12))
        ttk.Button(btns, text="Recover Interrupted Run", command=self._recover_trials).pack(side=tk.LEFT)

        prog = ttk.LabelFrame(self.tab_trials, text="Progress & Status", padding=10)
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

        sum_box = ttk.LabelFrame(self.tab_trials, text="Completion Summary", padding=8)
        sum_box.pack(fill=tk.BOTH, expand=True)
        self.trial_summary_text = scrolledtext.ScrolledText(sum_box, state=tk.DISABLED, font=("Consolas", 9))
        self.trial_summary_text.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------ Database
    def _build_database_tab(self) -> None:
        filt = ttk.LabelFrame(self.tab_database, text="Search & Filter", padding=10)
        filt.pack(fill=tk.X, pady=(0, 8))

        self.db_run_var = tk.StringVar(value="ALL")
        self.db_event_var = tk.StringVar(value="ALL")
        self.db_socket_var = tk.StringVar(value="ALL")
        self.db_search_var = tk.StringVar()

        ttk.Label(filt, text="Run ID:").pack(side=tk.LEFT)
        self.db_run_combo = ttk.Combobox(filt, textvariable=self.db_run_var, width=22, state="readonly")
        self.db_run_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filt, text="Event:").pack(side=tk.LEFT)
        self.db_event_combo = ttk.Combobox(
            filt, textvariable=self.db_event_var, values=["ALL", "E1", "E2"], width=8, state="readonly"
        )
        self.db_event_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filt, text="Socket:").pack(side=tk.LEFT)
        self.db_socket_combo = ttk.Combobox(filt, textvariable=self.db_socket_var, width=10, state="readonly")
        self.db_socket_combo.pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(filt, text="Search:").pack(side=tk.LEFT)
        ttk.Entry(filt, textvariable=self.db_search_var, width=20).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(filt, text="Apply / Refresh", command=self._refresh_database_tables).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(filt, text="Export Frames CSV", command=self._export_frames_csv).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(filt, text="Export Rejects CSV", command=self._export_rejects_csv).pack(side=tk.LEFT)

        sub_nb = ttk.Notebook(self.tab_database)
        sub_nb.pack(fill=tk.BOTH, expand=True)

        frames_tab = ttk.Frame(sub_nb)
        rejects_tab = ttk.Frame(sub_nb)
        sub_nb.add(frames_tab, text="Accepted Frames")
        sub_nb.add(rejects_tab, text="Rejected Frames")

        frame_cols = ("id", "received_timestamp", "run_id", "sequence_number", "event", "socket_id", "trial_id", "device_id", "measurement_value")
        self.frames_tree = ttk.Treeview(frames_tab, columns=frame_cols, show="headings")
        for col in frame_cols:
            self.frames_tree.heading(col, text=col)
            width = 160 if col in ("received_timestamp", "run_id") else 85
            self.frames_tree.column(col, width=width, anchor=tk.W)
        f_scroll = ttk.Scrollbar(frames_tab, orient=tk.VERTICAL, command=self.frames_tree.yview)
        self.frames_tree.configure(yscrollcommand=f_scroll.set)
        self.frames_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        f_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        rej_cols = ("id", "received_timestamp", "rejection_reason", "raw_frame")
        self.rejects_tree = ttk.Treeview(rejects_tab, columns=rej_cols, show="headings")
        for col in rej_cols:
            self.rejects_tree.heading(col, text=col)
            width = 300 if col in ("rejection_reason", "raw_frame") else 150
            self.rejects_tree.column(col, width=width, anchor=tk.W)
        r_scroll = ttk.Scrollbar(rejects_tab, orient=tk.VERTICAL, command=self.rejects_tree.yview)
        self.rejects_tree.configure(yscrollcommand=r_scroll.set)
        self.rejects_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        r_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    # ------------------------------------------------------------------ Pilot Analysis
    def _build_analysis_tab(self) -> None:
        ctrl = ttk.LabelFrame(self.tab_analysis, text="Analysis Filters & Actions", padding=10)
        ctrl.pack(fill=tk.X, pady=(0, 8))

        self.an_run_var = tk.StringVar(value="ALL")
        self.an_event_var = tk.StringVar(value="ALL")
        self.an_socket_var = tk.StringVar(value="ALL")
        self.an_sock_a_var = tk.StringVar(value="")
        self.an_sock_b_var = tk.StringVar(value="")

        ttk.Label(ctrl, text="Run ID:").pack(side=tk.LEFT)
        self.an_run_combo = ttk.Combobox(ctrl, textvariable=self.an_run_var, width=20, state="readonly")
        self.an_run_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(ctrl, text="Event:").pack(side=tk.LEFT)
        ttk.Combobox(
            ctrl, textvariable=self.an_event_var, values=["ALL", "E1", "E2"], width=7, state="readonly"
        ).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(ctrl, text="Socket Filter:").pack(side=tk.LEFT)
        self.an_socket_combo = ttk.Combobox(ctrl, textvariable=self.an_socket_var, width=8, state="readonly")
        self.an_socket_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(ctrl, text="Swap A:").pack(side=tk.LEFT)
        ttk.Entry(ctrl, textvariable=self.an_sock_a_var, width=7).pack(side=tk.LEFT, padx=(4, 6))
        ttk.Label(ctrl, text="Swap B:").pack(side=tk.LEFT)
        ttk.Entry(ctrl, textvariable=self.an_sock_b_var, width=7).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(ctrl, text="Run Analysis", command=self._run_pilot_analysis).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(ctrl, text="Export Report", command=self._export_analysis_report).pack(side=tk.LEFT)

        self.var_analysis_headline = tk.StringVar(value="Run analysis to inspect descriptive statistics and variance components.")
        ttk.Label(self.tab_analysis, textvariable=self.var_analysis_headline, style="Section.TLabel").pack(anchor=tk.W, pady=(0, 6))

        paned = ttk.PanedWindow(self.tab_analysis, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)

        tables_nb = ttk.Notebook(paned)
        paned.add(tables_nb, weight=1)

        # Within-socket table
        w_frame = ttk.Frame(tables_nb)
        tables_nb.add(w_frame, text="Within-Socket")
        w_cols = ("device_id", "socket_id", "count", "mean", "sample_variance", "sample_std", "status")
        self.within_tree = ttk.Treeview(w_frame, columns=w_cols, show="headings", height=7)
        for c in w_cols:
            self.within_tree.heading(c, text=c)
            self.within_tree.column(c, width=130, anchor=tk.W)
        self.within_tree.pack(fill=tk.BOTH, expand=True)

        # Between-socket table
        b_frame = ttk.Frame(tables_nb)
        tables_nb.add(b_frame, text="Between-Socket")
        b_cols = ("socket_id", "count", "device_count", "mean", "sample_variance", "sample_std")
        self.between_tree = ttk.Treeview(b_frame, columns=b_cols, show="headings", height=7)
        for c in b_cols:
            self.between_tree.heading(c, text=c)
            self.between_tree.column(c, width=140, anchor=tk.W)
        self.between_tree.pack(fill=tk.BOTH, expand=True)

        # Socket-swap table
        s_frame = ttk.Frame(tables_nb)
        tables_nb.add(s_frame, text="Socket-Swap Comparison")
        s_cols = ("device_id", "socket_a", "socket_b", "n_a", "n_b", "mean_a", "mean_b", "paired_difference")
        self.swap_tree = ttk.Treeview(s_frame, columns=s_cols, show="headings", height=7)
        for c in s_cols:
            self.swap_tree.heading(c, text=c)
            self.swap_tree.column(c, width=120, anchor=tk.W)
        self.swap_tree.pack(fill=tk.BOTH, expand=True)

        # Full Markdown Report tab
        r_frame = ttk.Frame(tables_nb)
        tables_nb.add(r_frame, text="Report Summary")
        self.analysis_report_text = scrolledtext.ScrolledText(r_frame, state=tk.DISABLED, font=("Consolas", 9))
        self.analysis_report_text.pack(fill=tk.BOTH, expand=True)

        # Charts pane
        chart_frame = ttk.LabelFrame(paned, text="Pilot Variance Charts", padding=6)
        paned.add(chart_frame, weight=1)
        self.figure = Figure(figsize=(10, 3.3), dpi=100)
        self.ax_between = self.figure.add_subplot(121)
        self.ax_swap = self.figure.add_subplot(122)
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._draw_empty_charts()

    # ------------------------------------------------------------------ Actions & Helpers
    def _append_dashboard_log(self, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.dashboard_log.configure(state=tk.NORMAL)
        self.dashboard_log.insert(tk.END, f"[{stamp}] {text}\n")
        self.dashboard_log.see(tk.END)
        self.dashboard_log.configure(state=tk.DISABLED)

    def _append_serial_line(self, res: VerificationResult) -> None:
        self.serial_log.configure(state=tk.NORMAL)
        if res.accepted and res.frame is not None:
            f = res.frame
            line = (
                f"[ACCEPTED] {res.received_timestamp} | run={f.run_id} seq={f.seq} "
                f"evt={f.event} sock={f.socket_id} dev={f.device_id} trial={f.trial_id} val={f.value}\n"
            )
            tag = "accepted"
        else:
            line = (
                f"[REJECTED] {res.received_timestamp} | reason={res.rejection_reason} | raw={res.raw_frame}\n"
            )
            tag = "rejected"
        self.serial_log.insert(tk.END, line, tag)
        # Keep display bounded to last 500 lines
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
        counts = self.db.get_counts_summary()
        self.var_accepted_count.set(str(counts["accepted"]))
        self.var_rejected_count.set(str(counts["rejected"]))
        self.var_e1_count.set(str(counts["E1"]))
        self.var_e2_count.set(str(counts["E2"]))
        self.var_current_run.set(self.current_run_id)

        rstats = self.receiver.get_stats()
        if rstats["connected"]:
            self.var_receiver_status.set(f"CONNECTED ({rstats['source_label']})")
        elif rstats["running"]:
            self.var_receiver_status.set(f"RUNNING ({rstats['source_label']})")
        else:
            self.var_receiver_status.set("IDLE (Simulated Ready)")

        self.var_serial_stats.set(
            f"Session: Accepted={rstats['accepted_count']} | Rejected={rstats['rejected_count']} "
            f"(Dup={rstats['duplicate_count']}, Malformed={rstats['malformed_count']})"
        )

    def _refresh_filter_options(self) -> None:
        runs = ["ALL"] + self.db.get_distinct_values("run_id")
        sockets = ["ALL"] + self.db.get_distinct_values("socket_id")
        self.db_run_combo["values"] = runs
        self.db_socket_combo["values"] = sockets
        self.an_run_combo["values"] = runs
        self.an_socket_combo["values"] = sockets

    def _refresh_all_views(self) -> None:
        self._refresh_dashboard_counts()
        self._refresh_filter_options()
        self._refresh_database_tables()

    def _connect_serial(self) -> None:
        port = self.port_var.get().strip()
        if not port:
            messagebox.showwarning("No COM Port", "Select or enter a COM port name, or use Simulated Data Mode.")
            return
        baud = int(self.baud_var.get())
        self.receiver.start_serial_background(port=port, baud_rate=baud)
        self._append_dashboard_log(f"Starting COM port receiver on {port} @ {baud}")

    def _disconnect_serial(self) -> None:
        self.receiver.stop()
        self._append_dashboard_log("Serial receiver disconnected.")
        self._refresh_dashboard_counts()

    def _clear_serial_monitor(self) -> None:
        self.serial_log.configure(state=tk.NORMAL)
        self.serial_log.delete("1.0", tk.END)
        self.serial_log.configure(state=tk.DISABLED)

    def _replay_jsonl_file(self) -> None:
        path = filedialog.askopenfilename(
            initialdir=str(self.config.paths.data_dir),
            title="Select JSONL Frame File",
            filetypes=[("JSONL / Text", "*.jsonl *.txt *.log"), ("All Files", "*.*")],
        )
        if not path:
            return
        self._append_dashboard_log(f"Replaying simulated frames from {Path(path).name}")
        self.receiver.start_file_background(path, delay_seconds=0.01)

    def _inject_test_burst(self) -> None:
        run_id = f"BURST-{datetime.now(timezone.utc).strftime('%H%M%S')}"
        self.current_run_id = run_id
        sim = MeasurementSimulator(
            SimulationConfig(
                run_id=run_id,
                devices=("D1", "D2"),
                sockets=("S1", "S2"),
                events=("E1", "E2"),
                repeats=2,
                inject_malformed=2,
                inject_duplicates=1,
                seed=42,
            ),
            protocol_config=self.config.protocol,
        )
        lines = sim.generate_raw_lines()
        threading.Thread(
            target=lambda: (
                self.receiver.receive_from_lines(lines, source_label="simulated-burst", delay_seconds=0.01),
                self._ui_queue.put(("refresh", None)),
            ),
            daemon=True,
        ).start()
        self._append_dashboard_log(f"Injected simulated test burst ({len(lines)} lines) for {run_id}.")

    def _quick_generate_pilot_dataset(self) -> None:
        run_id = f"PILOT-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        self.current_run_id = run_id
        sim = MeasurementSimulator(
            SimulationConfig(
                run_id=run_id,
                devices=("D1", "D2", "D3", "D4"),
                sockets=("S1", "S2"),
                events=("E1", "E2"),
                repeats=5,
                seed=42,
            ),
            protocol_config=self.config.protocol,
        )
        out_file = self.config.paths.data_dir / f"{run_id}.jsonl"
        sim.write_jsonl_file(out_file)

        def _worker() -> None:
            self.receiver.receive_from_file(out_file, delay_seconds=0.005)
            self._ui_queue.put(("status", f"Pilot dataset {run_id} loaded into SQLite."))
            self._ui_queue.put(("refresh", None))

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------ Trials actions
    def _parse_trial_config(self) -> TrialConfig:
        e1 = int(self.var_e1_target.get().strip())
        e2 = int(self.var_e2_target.get().strip())
        interval = float(self.var_interval.get().strip())
        devices = [d.strip() for d in self.var_devices.get().split(",") if d.strip()]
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
        )

    def _start_trials(self) -> None:
        try:
            cfg = self._parse_trial_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Trial Configuration", str(exc))
            return

        if self.trial_runner is not None and self.trial_runner.get_progress()["status"] == "RUNNING":
            messagebox.showinfo("Run Active", "Stop the current trial run before starting a new one.")
            return

        self.trial_runner = UnattendedTrialRunner(
            db=self.db,
            receiver=self.receiver,
            config=cfg,
            on_progress=lambda p: self._ui_queue.put(("trial_progress", p)),
            on_complete=lambda s: self._ui_queue.put(("trial_complete", s)),
        )
        self.current_run_id = self.trial_runner.state.run_id
        self.trial_runner.start(blocking=False)
        self._append_dashboard_log(f"Started unattended trial run {self.current_run_id}.")

    def _pause_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.pause()
            self._append_dashboard_log(f"Paused trial run {self.trial_runner.state.run_id}.")

    def _resume_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.resume(blocking=False)
            self._append_dashboard_log(f"Resumed trial run {self.trial_runner.state.run_id}.")

    def _stop_trials(self) -> None:
        if self.trial_runner is not None:
            self.trial_runner.stop()
            self._append_dashboard_log(f"Stopped trial run {self.trial_runner.state.run_id}.")
            self._refresh_all_views()

    def _recover_trials(self) -> None:
        recovered = UnattendedTrialRunner.recover(
            db=self.db,
            receiver=self.receiver,
            on_progress=lambda p: self._ui_queue.put(("trial_progress", p)),
            on_complete=lambda s: self._ui_queue.put(("trial_complete", s)),
        )
        if recovered is None:
            messagebox.showinfo("Recovery", "No interrupted or paused trial runs found in database.")
            return
        self.trial_runner = recovered
        self.current_run_id = recovered.state.run_id
        self._update_trial_progress_ui(recovered.get_progress())
        self._append_dashboard_log(
            f"Recovered run {self.current_run_id} (E1={recovered.state.e1_completed}/{recovered.state.e1_target}, "
            f"E2={recovered.state.e2_completed}/{recovered.state.e2_target}). Click Resume to continue."
        )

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

    # ------------------------------------------------------------------ Database actions
    def _refresh_database_tables(self) -> None:
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        event = None if self.db_event_var.get() in ("", "ALL") else self.db_event_var.get()
        socket_id = None if self.db_socket_var.get() in ("", "ALL") else self.db_socket_var.get()
        search = self.db_search_var.get().strip() or None

        frames = self.db.query_frames(
            run_id=run_id, event=event, socket_id=socket_id, search=search, limit=500, order_desc=True
        )
        rejects = self.db.query_rejects(search=search, limit=500, order_desc=True)

        self.frames_tree.delete(*self.frames_tree.get_children())
        for r in frames:
            self.frames_tree.insert(
                "",
                tk.END,
                values=(
                    r["id"],
                    r["received_timestamp"],
                    r["run_id"],
                    r["sequence_number"],
                    r["event"],
                    r["socket_id"],
                    r["trial_id"],
                    r["device_id"],
                    f"{r['measurement_value']:.6f}",
                ),
            )

        self.rejects_tree.delete(*self.rejects_tree.get_children())
        for r in rejects:
            self.rejects_tree.insert(
                "",
                tk.END,
                values=(r["id"], r["received_timestamp"], r["rejection_reason"], r["raw_frame"]),
            )

    def _export_frames_csv(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.exports_dir / f"frames_{stamp}.csv"
        run_id = None if self.db_run_var.get() in ("", "ALL") else self.db_run_var.get()
        event = None if self.db_event_var.get() in ("", "ALL") else self.db_event_var.get()
        socket_id = None if self.db_socket_var.get() in ("", "ALL") else self.db_socket_var.get()
        search = self.db_search_var.get().strip() or None
        n = self.db.export_frames_csv(dest, run_id=run_id, event=event, socket_id=socket_id, search=search)
        self._append_dashboard_log(f"Exported {n} frames to {dest}")
        messagebox.showinfo("CSV Export", f"Exported {n} frames to:\n{dest}")

    def _export_rejects_csv(self) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.exports_dir / f"rejects_{stamp}.csv"
        search = self.db_search_var.get().strip() or None
        n = self.db.export_rejects_csv(dest, search=search)
        self._append_dashboard_log(f"Exported {n} rejects to {dest}")
        messagebox.showinfo("CSV Export", f"Exported {n} rejects to:\n{dest}")

    # ------------------------------------------------------------------ Analysis actions
    def _run_pilot_analysis(self) -> None:
        run_id = None if self.an_run_var.get() in ("", "ALL") else self.an_run_var.get()
        event = None if self.an_event_var.get() in ("", "ALL") else self.an_event_var.get()
        socket_id = None if self.an_socket_var.get() in ("", "ALL") else self.an_socket_var.get()
        sock_a = self.an_sock_a_var.get().strip() or None
        sock_b = self.an_sock_b_var.get().strip() or None

        def _worker() -> None:
            report = self.analyzer.run_full_analysis(
                run_id=run_id,
                event=event,
                socket_id=socket_id,
                socket_a=sock_a,
                socket_b=sock_b,
            )
            self._ui_queue.put(("analysis_done", report))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_analysis_report(self, report: Dict[str, Any]) -> None:
        self._last_report = report
        w = report["within_socket"]
        b = report["between_socket"]
        s = report["socket_swap"]

        pooled = w["variance_components"]["pooled_within_repeatability_variance"]
        var_betw = b["descriptive"]["variance_between_socket_means"]
        comp_betw = b["variance_components"]["estimated_between_socket_variance_component"]
        mean_diff = s["descriptive"]["mean_paired_difference"]
        fmt = PilotVarianceAnalyzer._fmt

        self.var_analysis_headline.set(
            f"N={report['observation_count']} | Pooled Within Var={fmt(pooled, 5)} | "
            f"Between-Socket Means Var={fmt(var_betw, 5)} | ANOVA Between Comp={fmt(comp_betw, 5)} | "
            f"Swap Mean Diff={fmt(mean_diff, 5)}"
        )

        self.within_tree.delete(*self.within_tree.get_children())
        for g in w["descriptive"]["groups"]:
            self.within_tree.insert(
                "",
                tk.END,
                values=(
                    g["device_id"],
                    g["socket_id"],
                    g["count"],
                    fmt(g["mean"], 5),
                    fmt(g["sample_variance"], 6),
                    fmt(g["sample_std"], 5),
                    g["status"],
                ),
            )

        self.between_tree.delete(*self.between_tree.get_children())
        for sk in b["descriptive"]["sockets"]:
            self.between_tree.insert(
                "",
                tk.END,
                values=(
                    sk["socket_id"],
                    sk["count"],
                    sk["device_count"],
                    fmt(sk["mean"], 5),
                    fmt(sk["sample_variance"], 6),
                    fmt(sk["sample_std"], 5),
                ),
            )

        self.swap_tree.delete(*self.swap_tree.get_children())
        for p in s["descriptive"]["pairs"]:
            self.swap_tree.insert(
                "",
                tk.END,
                values=(
                    p["device_id"],
                    p["socket_a"],
                    p["socket_b"],
                    p["n_a"],
                    p["n_b"],
                    fmt(p["mean_a"], 5),
                    fmt(p["mean_b"], 5),
                    fmt(p["paired_difference"], 5),
                ),
            )

        md = PilotVarianceAnalyzer.format_report(report)
        self.analysis_report_text.configure(state=tk.NORMAL)
        self.analysis_report_text.delete("1.0", tk.END)
        self.analysis_report_text.insert(tk.END, md)
        self.analysis_report_text.configure(state=tk.DISABLED)

        self._update_charts(report)

    def _draw_empty_charts(self) -> None:
        self.ax_between.clear()
        self.ax_between.set_title("Between-Socket Means (+/- SD)")
        self.ax_between.text(0.5, 0.5, "No analysis data yet", ha="center", va="center")
        self.ax_swap.clear()
        self.ax_swap.set_title("Socket-Swap Paired Differences")
        self.ax_swap.text(0.5, 0.5, "No analysis data yet", ha="center", va="center")
        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _update_charts(self, report: Dict[str, Any]) -> None:
        self.ax_between.clear()
        sockets = report["between_socket"]["descriptive"]["sockets"]
        if sockets:
            labels = [sk["socket_id"] for sk in sockets]
            means = [sk["mean"] for sk in sockets]
            stds = [sk["sample_std"] or 0.0 for sk in sockets]
            self.ax_between.bar(labels, means, yerr=stds, capsize=5, color="#3B7DDD", alpha=0.85)
            self.ax_between.set_ylabel("Measurement Value")
            self.ax_between.set_title("Between-Socket Means (+/- Sample SD)")
            self.ax_between.grid(axis="y", alpha=0.3)
        else:
            self.ax_between.text(0.5, 0.5, "No socket data", ha="center", va="center")
            self.ax_between.set_title("Between-Socket Means")

        self.ax_swap.clear()
        pairs = report["socket_swap"]["descriptive"]["pairs"]
        if pairs:
            devs = [p["device_id"] for p in pairs]
            diffs = [p["paired_difference"] for p in pairs]
            colors = ["#0D9488" if d >= 0 else "#E11D48" for d in diffs]
            self.ax_swap.bar(devs, diffs, color=colors, alpha=0.85)
            self.ax_swap.axhline(0.0, color="#333333", linewidth=1.0, linestyle="--")
            self.ax_swap.set_ylabel(report["socket_swap"]["difference_convention"])
            self.ax_swap.set_title("Socket-Swap Paired Differences")
            self.ax_swap.grid(axis="y", alpha=0.3)
        else:
            self.ax_swap.text(0.5, 0.5, "No paired socket-swap data", ha="center", va="center")
            self.ax_swap.set_title("Socket-Swap Paired Differences")

        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _export_analysis_report(self) -> None:
        run_id = None if self.an_run_var.get() in ("", "ALL") else self.an_run_var.get()
        event = None if self.an_event_var.get() in ("", "ALL") else self.an_event_var.get()
        socket_id = None if self.an_socket_var.get() in ("", "ALL") else self.an_socket_var.get()
        sock_a = self.an_sock_a_var.get().strip() or None
        sock_b = self.an_sock_b_var.get().strip() or None

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = self.config.paths.reports_dir / f"pilot_variance_{stamp}.md"
        md_path, json_path, report = self.analyzer.export_report(
            dest,
            run_id=run_id,
            event=event,
            socket_id=socket_id,
            socket_a=sock_a,
            socket_b=sock_b,
        )
        self._apply_analysis_report(report)
        self._append_dashboard_log(f"Exported variance report to {md_path}")
        messagebox.showinfo("Report Exported", f"Saved report:\n{md_path}\n{json_path}")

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
                if res.accepted and res.frame is not None:
                    self.current_run_id = res.frame.run_id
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
                self._append_dashboard_log(f"Completed run {summary['run_id']}.")
                self._refresh_all_views()
            elif kind == "refresh":
                self._refresh_all_views()
            elif kind == "analysis_done":
                self._apply_analysis_report(payload)

        self.root.after(150, self._poll_ui_queue)

    def on_close(self) -> None:
        """Stop background workers and close SQLite cleanly."""
        try:
            if self.trial_runner is not None:
                self.trial_runner.stop(timeout=1.5)
            self.receiver.stop(timeout=1.5)
        finally:
            self.db.close()
            self.root.destroy()


def launch_dashboard(config: Optional[AppConfig] = None) -> None:
    """Create and run the Tkinter desktop dashboard."""
    root = tk.Tk()
    VDashboardApp(root, config=config)
    root.mainloop()

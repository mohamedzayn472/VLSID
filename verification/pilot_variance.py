"""Pilot statistical variance analysis: within-socket, between-socket, and socket-swap."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from database import DatabaseManager


def _mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def _sample_variance(values: Sequence[float]) -> Optional[float]:
    n = len(values)
    if n < 2:
        return None
    mu = sum(values) / n
    return sum((x - mu) ** 2 for x in values) / (n - 1)


def _sample_std(values: Sequence[float]) -> Optional[float]:
    var = _sample_variance(values)
    return math.sqrt(var) if var is not None else None


@dataclass
class WithinGroupStats:
    """Descriptive statistics for repeated measurements of one (device_id, socket_id)."""

    device_id: str
    socket_id: str
    count: int
    mean: float
    sample_variance: Optional[float]
    sample_std: Optional[float]
    status: str  # "ok" or "insufficient_samples"


@dataclass
class SocketSummaryStats:
    """Descriptive statistics for all measurements recorded on a single socket."""

    socket_id: str
    count: int
    device_count: int
    mean: float
    sample_variance: Optional[float]
    sample_std: Optional[float]


@dataclass
class SocketSwapPair:
    """Paired measurement comparison for one device across Socket A and Socket B."""

    device_id: str
    socket_a: str
    socket_b: str
    n_a: int
    n_b: int
    mean_a: float
    mean_b: float
    paired_difference: float  # mean_b - mean_a


@dataclass
class MissingSwapEntry:
    """Identifies a device missing measurements in either Socket A or Socket B."""

    device_id: str
    present_sockets: List[str]
    missing_sockets: List[str]
    observation_counts: Dict[str, int]


class PilotVarianceAnalyzer:
    """Performs within-socket, between-socket, and socket-swap variance analysis on SQLite data."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def fetch_observations(
        self,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Load filtered accepted frame rows from SQLite."""
        return self.db.query_frames(
            run_id=run_id or None,
            event=event or None,
            socket_id=socket_id or None,
        )

    def analyze_within_socket(
        self,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """A. Within-socket repeatability analysis across (device_id, socket_id) groups."""
        obs = rows if rows is not None else self.fetch_observations(
            run_id=run_id, event=event, socket_id=socket_id
        )
        if not obs:
            return {
                "status": "empty",
                "message": "No observations matched the filter criteria.",
                "total_observations": 0,
                "group_count": 0,
                "descriptive": {"groups": []},
                "variance_components": {
                    "pooled_within_repeatability_variance": None,
                    "pooled_within_repeatability_std": None,
                    "degrees_of_freedom": 0,
                    "eligible_groups": 0,
                },
            }

        grouped: Dict[Tuple[str, str], List[float]] = defaultdict(list)
        for r in obs:
            grouped[(str(r["device_id"]), str(r["socket_id"]))].append(float(r["measurement_value"]))

        groups: List[WithinGroupStats] = []
        ss_within = 0.0
        df_within = 0
        eligible_groups = 0

        for (dev, sock) in sorted(grouped.keys()):
            vals = grouped[(dev, sock)]
            n = len(vals)
            mu = _mean(vals)
            var = _sample_variance(vals)
            sd = math.sqrt(var) if var is not None else None
            status = "ok" if n >= 2 else "insufficient_samples"
            if var is not None:
                ss_within += (n - 1) * var
                df_within += n - 1
                eligible_groups += 1

            groups.append(
                WithinGroupStats(
                    device_id=dev,
                    socket_id=sock,
                    count=n,
                    mean=float(mu),  # non-empty
                    sample_variance=var,
                    sample_std=sd,
                    status=status,
                )
            )

        pooled_var = (ss_within / df_within) if df_within > 0 else None
        pooled_sd = math.sqrt(pooled_var) if pooled_var is not None else None
        overall_status = "ok" if pooled_var is not None else "insufficient_samples"
        msg = (
            "Pooled within-group repeatability variance computed."
            if pooled_var is not None
            else "Insufficient repeated measurements (need >= 2 samples in at least one device-socket group)."
        )

        return {
            "status": overall_status,
            "message": msg,
            "total_observations": len(obs),
            "group_count": len(groups),
            "descriptive": {
                "groups": [asdict(g) for g in groups],
            },
            "variance_components": {
                "pooled_within_repeatability_variance": pooled_var,
                "pooled_within_repeatability_std": pooled_sd,
                "degrees_of_freedom": df_within,
                "eligible_groups": eligible_groups,
                "estimator_note": "Pooled sample variance across repeated (device_id, socket_id) cells (MS_within).",
            },
        }

    def analyze_between_socket(
        self,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """B. Between-socket comparison: descriptive socket stats + ANOVA component estimate."""
        obs = rows if rows is not None else self.fetch_observations(
            run_id=run_id, event=event, socket_id=socket_id
        )
        if not obs:
            return {
                "status": "empty",
                "message": "No observations matched the filter criteria.",
                "total_observations": 0,
                "socket_count": 0,
                "descriptive": {
                    "sockets": [],
                    "variance_between_socket_means": None,
                    "std_between_socket_means": None,
                },
                "variance_components": {
                    "ms_between": None,
                    "ms_within": None,
                    "effective_group_size_n0": None,
                    "estimated_between_socket_variance_component": None,
                },
            }

        by_socket: Dict[str, List[float]] = defaultdict(list)
        devices_by_socket: Dict[str, set[str]] = defaultdict(set)
        for r in obs:
            sock = str(r["socket_id"])
            by_socket[sock].append(float(r["measurement_value"]))
            devices_by_socket[sock].add(str(r["device_id"]))

        socket_stats: List[SocketSummaryStats] = []
        socket_means: List[float] = []
        for sock in sorted(by_socket.keys()):
            vals = by_socket[sock]
            mu = float(_mean(vals))
            var = _sample_variance(vals)
            sd = math.sqrt(var) if var is not None else None
            socket_means.append(mu)
            socket_stats.append(
                SocketSummaryStats(
                    socket_id=sock,
                    count=len(vals),
                    device_count=len(devices_by_socket[sock]),
                    mean=mu,
                    sample_variance=var,
                    sample_std=sd,
                )
            )

        k = len(socket_stats)
        var_socket_means = _sample_variance(socket_means) if k >= 2 else None
        std_socket_means = math.sqrt(var_socket_means) if var_socket_means is not None else None

        # Formal one-way ANOVA decomposition across sockets
        total_n = len(obs)
        grand_mean = sum(float(r["measurement_value"]) for r in obs) / total_n
        ms_between: Optional[float] = None
        ms_within: Optional[float] = None
        n0: Optional[float] = None
        sigma2_between_comp: Optional[float] = None

        if k >= 2:
            ss_between = sum(s.count * ((s.mean - grand_mean) ** 2) for s in socket_stats)
            df_between = k - 1
            ms_between = ss_between / df_between

            ss_within = 0.0
            df_within = 0
            for sock, vals in by_socket.items():
                if len(vals) >= 2:
                    mu = sum(vals) / len(vals)
                    ss_within += sum((x - mu) ** 2 for x in vals)
                    df_within += len(vals) - 1

            if df_within > 0:
                ms_within = ss_within / df_within
                sum_n_sq = sum(s.count ** 2 for s in socket_stats)
                n0 = (total_n - (sum_n_sq / total_n)) / (k - 1)
                if n0 > 0:
                    sigma2_between_comp = max(0.0, (ms_between - ms_within) / n0)

        status = "ok" if k >= 2 else "insufficient_sockets"
        message = (
            "Between-socket analysis completed."
            if k >= 2
            else f"At least 2 sockets are required for between-socket comparison (found {k})."
        )

        return {
            "status": status,
            "message": message,
            "total_observations": total_n,
            "socket_count": k,
            "descriptive": {
                "sockets": [asdict(s) for s in socket_stats],
                "variance_between_socket_means": var_socket_means,
                "std_between_socket_means": std_socket_means,
            },
            "variance_components": {
                "ms_between": ms_between,
                "ms_within": ms_within,
                "effective_group_size_n0": n0,
                "estimated_between_socket_variance_component": sigma2_between_comp,
                "estimator_note": (
                    "One-way ANOVA random-effects component max(0, (MS_between - MS_within) / n0). "
                    "Distinct from descriptive sample variance of socket means."
                ),
            },
        }

    def analyze_socket_swap(
        self,
        *,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """C. Paired socket-swap analysis comparing the same device at Socket A and Socket B."""
        obs = rows if rows is not None else self.fetch_observations(run_id=run_id, event=event)
        if not obs:
            return {
                "status": "empty",
                "message": "No observations matched the filter criteria.",
                "socket_a": socket_a,
                "socket_b": socket_b,
                "difference_convention": "Socket B - Socket A",
                "descriptive": {
                    "paired_count": 0,
                    "mean_paired_difference": None,
                    "std_paired_difference": None,
                    "variance_paired_difference": None,
                    "pairs": [],
                },
                "missing_measurements": [],
            }

        available_sockets = sorted({str(r["socket_id"]) for r in obs})
        if socket_a is None or socket_b is None:
            if len(available_sockets) < 2:
                return {
                    "status": "insufficient_sockets",
                    "message": (
                        f"Need at least 2 distinct sockets for socket-swap analysis "
                        f"(found {available_sockets})."
                    ),
                    "socket_a": available_sockets[0] if available_sockets else socket_a,
                    "socket_b": socket_b,
                    "difference_convention": "Socket B - Socket A",
                    "descriptive": {
                        "paired_count": 0,
                        "mean_paired_difference": None,
                        "std_paired_difference": None,
                        "variance_paired_difference": None,
                        "pairs": [],
                    },
                    "missing_measurements": [],
                }
            socket_a = socket_a or available_sockets[0]
            remaining = [s for s in available_sockets if s != socket_a]
            socket_b = socket_b or remaining[0]

        if socket_a == socket_b:
            return {
                "status": "invalid_sockets",
                "message": f"Socket A and Socket B must be distinct (got {socket_a!r}).",
                "socket_a": socket_a,
                "socket_b": socket_b,
                "difference_convention": "Socket B - Socket A",
                "descriptive": {
                    "paired_count": 0,
                    "mean_paired_difference": None,
                    "std_paired_difference": None,
                    "variance_paired_difference": None,
                    "pairs": [],
                },
                "missing_measurements": [],
            }

        by_device_socket: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
        for r in obs:
            sock = str(r["socket_id"])
            if sock in (socket_a, socket_b):
                by_device_socket[str(r["device_id"])][sock].append(float(r["measurement_value"]))

        pairs: List[SocketSwapPair] = []
        missing: List[MissingSwapEntry] = []

        for dev in sorted(by_device_socket.keys()):
            sock_map = by_device_socket[dev]
            vals_a = sock_map.get(socket_a, [])
            vals_b = sock_map.get(socket_b, [])
            if vals_a and vals_b:
                mean_a = float(_mean(vals_a))
                mean_b = float(_mean(vals_b))
                pairs.append(
                    SocketSwapPair(
                        device_id=dev,
                        socket_a=socket_a,
                        socket_b=socket_b,
                        n_a=len(vals_a),
                        n_b=len(vals_b),
                        mean_a=mean_a,
                        mean_b=mean_b,
                        paired_difference=mean_b - mean_a,
                    )
                )
            else:
                present = [s for s in (socket_a, socket_b) if sock_map.get(s)]
                absent = [s for s in (socket_a, socket_b) if not sock_map.get(s)]
                missing.append(
                    MissingSwapEntry(
                        device_id=dev,
                        present_sockets=present,
                        missing_sockets=absent,
                        observation_counts={socket_a: len(vals_a), socket_b: len(vals_b)},
                    )
                )

        diffs = [p.paired_difference for p in pairs]
        mean_diff = _mean(diffs)
        var_diff = _sample_variance(diffs)
        std_diff = math.sqrt(var_diff) if var_diff is not None else None

        if not pairs:
            status = "no_complete_pairs"
            message = f"No devices had measurements in both {socket_a} and {socket_b}."
        elif len(pairs) < 2:
            status = "insufficient_samples"
            message = (
                f"Only 1 paired device found between {socket_a} and {socket_b}; "
                "SD of paired differences requires >= 2 paired devices."
            )
        else:
            status = "ok"
            message = f"Socket-swap paired comparison completed for {socket_a} vs {socket_b}."

        return {
            "status": status,
            "message": message,
            "socket_a": socket_a,
            "socket_b": socket_b,
            "difference_convention": f"{socket_b} - {socket_a}",
            "descriptive": {
                "paired_count": len(pairs),
                "mean_paired_difference": mean_diff,
                "std_paired_difference": std_diff,
                "variance_paired_difference": var_diff,
                "pairs": [asdict(p) for p in pairs],
            },
            "missing_count": len(missing),
            "missing_measurements": [asdict(m) for m in missing],
        }

    def run_full_analysis(
        self,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run all three pilot analyses (within-socket, between-socket, socket-swap)."""
        rows = self.fetch_observations(run_id=run_id, event=event, socket_id=socket_id)
        swap_rows = (
            rows
            if socket_id is None
            else self.fetch_observations(run_id=run_id, event=event)
        )
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "filters": {
                "run_id": run_id or "ALL",
                "event": event or "ALL",
                "socket_id": socket_id or "ALL",
                "socket_a": socket_a,
                "socket_b": socket_b,
            },
            "observation_count": len(rows),
            "within_socket": self.analyze_within_socket(rows=rows),
            "between_socket": self.analyze_between_socket(rows=rows),
            "socket_swap": self.analyze_socket_swap(
                socket_a=socket_a,
                socket_b=socket_b,
                rows=swap_rows if socket_a and socket_b else rows,
            ),
        }

    @staticmethod
    def _fmt(val: Optional[float], digits: int = 6) -> str:
        if val is None:
            return "N/A"
        return f"{val:.{digits}f}"

    @classmethod
    def format_report(cls, report: Dict[str, Any]) -> str:
        """Render a complete human-readable Markdown analysis report."""
        f = report["filters"]
        w = report["within_socket"]
        b = report["between_socket"]
        s = report["socket_swap"]

        lines: List[str] = [
            "# Pilot Variance Analysis Report",
            "",
            f"- **Generated At (UTC):** {report['generated_at']}",
            f"- **Filters:** `run_id={f['run_id']}`, `event={f['event']}`, `socket_id={f['socket_id']}`",
            f"- **Matched Observations:** {report['observation_count']}",
            "",
            "> **Note on Statistical Distinction:** Descriptive sample statistics (group means, sample variances, SDs, paired differences) are reported separately from formally estimated ANOVA variance components (`MS_within` repeatability and `sigma^2_between`).",
            "",
            "---",
            "",
            "## A. Within-Socket Analysis (Device x Socket Repeatability)",
            f"- **Status:** {w['status']} — {w['message']}",
            "",
            "### Descriptive Statistics (Per Device-Socket Group)",
            "",
            "| Device | Socket | N | Mean | Sample Variance (s^2) | Sample Std Dev (s) | Status |",
            "| --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]

        groups = w["descriptive"]["groups"]
        if groups:
            for g in groups:
                lines.append(
                    f"| {g['device_id']} | {g['socket_id']} | {g['count']} | "
                    f"{cls._fmt(g['mean'])} | {cls._fmt(g['sample_variance'])} | "
                    f"{cls._fmt(g['sample_std'])} | {g['status']} |"
                )
        else:
            lines.append("| (none) | - | 0 | N/A | N/A | N/A | empty |")

        w_vc = w["variance_components"]
        lines.extend(
            [
                "",
                "### Formally Estimated Variance Component (Within-Group Repeatability)",
                f"- **Pooled Within-Group Repeatability Variance (`MS_within`):** `{cls._fmt(w_vc['pooled_within_repeatability_variance'])}`",
                f"- **Pooled Within-Group Repeatability SD:** `{cls._fmt(w_vc['pooled_within_repeatability_std'])}`",
                f"- **Total Degrees of Freedom (`df_within`):** `{w_vc['degrees_of_freedom']}` (across `{w_vc['eligible_groups']}` groups with N >= 2)",
                "",
                "---",
                "",
                "## B. Between-Socket Analysis",
                f"- **Status:** {b['status']} — {b['message']}",
                "",
                "### Descriptive Statistics (Socket-Wise Summaries)",
                "",
                "| Socket | Observations (N) | Distinct Devices | Mean | Sample Variance (s^2) | Sample Std Dev (s) |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )

        sockets = b["descriptive"]["sockets"]
        if sockets:
            for sk in sockets:
                lines.append(
                    f"| {sk['socket_id']} | {sk['count']} | {sk['device_count']} | "
                    f"{cls._fmt(sk['mean'])} | {cls._fmt(sk['sample_variance'])} | {cls._fmt(sk['sample_std'])} |"
                )
        else:
            lines.append("| (none) | 0 | 0 | N/A | N/A | N/A |")

        b_desc = b["descriptive"]
        b_vc = b["variance_components"]
        lines.extend(
            [
                "",
                f"- **Descriptive Variance Between Socket Means (`ddof=1`):** `{cls._fmt(b_desc['variance_between_socket_means'])}`",
                f"- **Descriptive Std Dev Between Socket Means (`ddof=1`):** `{cls._fmt(b_desc['std_between_socket_means'])}`",
                "",
                "### Formally Estimated Variance Components (One-Way ANOVA Across Sockets)",
                f"- **Mean Square Between Sockets (`MS_between`):** `{cls._fmt(b_vc['ms_between'])}`",
                f"- **Mean Square Within Sockets (`MS_within`):** `{cls._fmt(b_vc['ms_within'])}`",
                f"- **Effective Group Size (`n0`):** `{cls._fmt(b_vc['effective_group_size_n0'], 4)}`",
                f"- **Estimated Between-Socket Variance Component (`sigma^2_between`):** `{cls._fmt(b_vc['estimated_between_socket_variance_component'])}`",
                "",
                "---",
                "",
                "## C. Socket-Swap Analysis (Paired Device Comparison)",
                f"- **Status:** {s['status']} — {s['message']}",
                f"- **Paired Sockets:** `{s.get('socket_a')}` vs `{s.get('socket_b')}` (Difference = `{s.get('difference_convention')}`)",
                "",
                "### Descriptive Paired Comparison",
                "",
                "| Device | N (A) | N (B) | Mean (A) | Mean (B) | Paired Difference (B - A) |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )

        pairs = s["descriptive"]["pairs"]
        if pairs:
            for p in pairs:
                lines.append(
                    f"| {p['device_id']} | {p['n_a']} | {p['n_b']} | "
                    f"{cls._fmt(p['mean_a'])} | {cls._fmt(p['mean_b'])} | {cls._fmt(p['paired_difference'])} |"
                )
        else:
            lines.append("| (none) | 0 | 0 | N/A | N/A | N/A |")

        s_desc = s["descriptive"]
        lines.extend(
            [
                "",
                f"- **Complete Paired Devices:** `{s_desc['paired_count']}`",
                f"- **Mean Paired Difference:** `{cls._fmt(s_desc['mean_paired_difference'])}`",
                f"- **Std Dev of Paired Differences (`ddof=1`):** `{cls._fmt(s_desc['std_paired_difference'])}`",
                f"- **Variance of Paired Differences (`ddof=1`):** `{cls._fmt(s_desc['variance_paired_difference'])}`",
                "",
                "### Missing Measurements",
            ]
        )

        missing = s.get("missing_measurements", [])
        if missing:
            lines.extend(
                [
                    "",
                    "| Device | Present Sockets | Missing Sockets | Counts |",
                    "| --- | --- | --- | --- |",
                ]
            )
            for m in missing:
                lines.append(
                    f"| {m['device_id']} | {', '.join(m['present_sockets'])} | "
                    f"{', '.join(m['missing_sockets'])} | {json.dumps(m['observation_counts'])} |"
                )
        else:
            lines.append("- None (all observed devices in the selected pair had measurements on both sockets).")

        return "\n".join(lines) + "\n"

    def export_report(
        self,
        output_path: Path | str,
        *,
        run_id: Optional[str] = None,
        event: Optional[str] = None,
        socket_id: Optional[str] = None,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
        also_json: bool = True,
    ) -> Tuple[Path, Optional[Path], Dict[str, Any]]:
        """Run analysis and export Markdown report (and optional JSON report) to disk."""
        report = self.run_full_analysis(
            run_id=run_id,
            event=event,
            socket_id=socket_id,
            socket_a=socket_a,
            socket_b=socket_b,
        )
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(self.format_report(report), encoding="utf-8")

        json_path: Optional[Path] = None
        if also_json:
            json_path = dest.with_suffix(".json")
            json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return dest, json_path, report

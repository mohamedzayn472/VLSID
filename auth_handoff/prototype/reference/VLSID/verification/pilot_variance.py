"""Three-feature ThermoSeal pilot variance analysis and 6 December Pilot Gate evaluation."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .database import DatabaseManager


THERMAL_FEATURES: Tuple[str, ...] = (
    "baseline_mohm",
    "gain_mohm_per_mw",
    "tau_ms",
)
PILOT_EVENT_TYPES: Tuple[str, ...] = ("NORMAL", "ENROLL", "PILOT")


def _mean(values: Sequence[float]) -> Optional[float]:
    return (sum(values) / len(values)) if values else None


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
class SocketSwapPair:
    """Paired measurement comparison for one sensor/device across Socket A and Socket B."""

    sensor_id: str
    device_id: int
    socket_a: str
    socket_b: str
    n_a: int
    n_b: int
    mean_a: float
    mean_b: float
    paired_difference: float  # mean_b - mean_a
    sessions_a: List[str]
    sessions_b: List[str]
    reseats_a: List[str]
    reseats_b: List[str]


class PilotVarianceAnalyzer:
    """Performs within-sensor, between-sensor, socket-swap, dropout, and Pilot Gate analyses."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _fetch_pilot_frames(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        include_synthetic: bool = False,
        valid_only: bool = True,
    ) -> List[Dict[str, Any]]:
        rows = self.db.query_frames(
            run_id=run_id or None,
            event_type=event_type or None,
            socket_id=socket_id or None,
            include_synthetic=include_synthetic,
            valid_only=valid_only,
        )
        if event_type is None:
            rows = [r for r in rows if r["event_type"] in PILOT_EVENT_TYPES]
        return rows

    def _fetch_pilot_attempted(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        include_synthetic: bool = False,
    ) -> List[Dict[str, Any]]:
        rows = self.db.query_attempted_windows(
            run_id=run_id or None,
            event_type=event_type or None,
            socket_id=socket_id or None,
            include_synthetic=include_synthetic,
        )
        if event_type is None:
            rows = [r for r in rows if r["event_type"] in PILOT_EVENT_TYPES]
        return rows

    # ------------------------------------------------------------------ A. Within-sensor
    def analyze_within_sensor(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        include_synthetic: bool = False,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """A. Within-sensor variance grouped by (sensor_id, session_id, reseat_id, cycle_id)."""
        obs = rows if rows is not None else self._fetch_pilot_frames(
            run_id=run_id,
            event_type=event_type,
            socket_id=socket_id,
            include_synthetic=include_synthetic,
            valid_only=True,
        )
        if not obs:
            return {
                "status": "empty",
                "message": "No valid pilot observations matched the filter criteria.",
                "total_valid_observations": 0,
                "sensor_count": 0,
                "sensors": [],
                "reseat_groups": [],
                "features": {
                    feat: {"pooled_within_sensor_variance": None, "pooled_within_sensor_std": None}
                    for feat in THERMAL_FEATURES
                },
            }

        by_sensor: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        by_reseat: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        by_cycle: Dict[Tuple[str, str, str, Any], List[Dict[str, Any]]] = defaultdict(list)

        for r in obs:
            sid = str(r["sensor_id"])
            sess = str(r["session_id"])
            res = str(r["reseat_id"])
            cyc = r["cycle_id"] if r["cycle_id"] is not None else r["seq"]
            by_sensor[sid].append(r)
            by_reseat[(sid, sess, res)].append(r)
            by_cycle[(sid, sess, res, cyc)].append(r)

        reseat_group_rows: List[Dict[str, Any]] = []
        for (sid, sess, res) in sorted(by_reseat.keys()):
            cell = by_reseat[(sid, sess, res)]
            entry: Dict[str, Any] = {
                "sensor_id": sid,
                "session_id": sess,
                "reseat_id": res,
                "valid_cycles": len(cell),
                "features": {},
            }
            for feat in THERMAL_FEATURES:
                vals = [float(x[feat]) for x in cell]
                entry["features"][feat] = {
                    "mean": _mean(vals),
                    "sample_variance": _sample_variance(vals),
                    "sample_std": _sample_std(vals),
                }
            reseat_group_rows.append(entry)

        sensor_summaries: List[Dict[str, Any]] = []
        pooled_within_ss: Dict[str, float] = {f: 0.0 for f in THERMAL_FEATURES}
        pooled_within_df: Dict[str, int] = {f: 0 for f in THERMAL_FEATURES}

        for sid in sorted(by_sensor.keys()):
            s_rows = by_sensor[sid]
            reseat_keys = sorted({(str(r["session_id"]), str(r["reseat_id"])) for r in s_rows})
            cycle_keys = sorted(
                {(str(r["session_id"]), str(r["reseat_id"]), r["cycle_id"] or r["seq"]) for r in s_rows}
            )
            sessions = sorted({str(r["session_id"]) for r in s_rows})

            feat_stats: Dict[str, Dict[str, Any]] = {}
            for feat in THERMAL_FEATURES:
                all_vals = [float(r[feat]) for r in s_rows]
                overall_mean = _mean(all_vals)
                total_var = _sample_variance(all_vals)
                total_std = math.sqrt(total_var) if total_var is not None else None

                if total_var is not None:
                    pooled_within_ss[feat] += (len(all_vals) - 1) * total_var
                    pooled_within_df[feat] += len(all_vals) - 1

                rep_ss = 0.0
                rep_df = 0
                reseat_means: List[float] = []
                for sess, res in reseat_keys:
                    cell_vals = [float(r[feat]) for r in by_reseat[(sid, sess, res)]]
                    if cell_vals:
                        reseat_means.append(float(_mean(cell_vals)))
                    if len(cell_vals) >= 2:
                        rep_ss += (len(cell_vals) - 1) * float(_sample_variance(cell_vals))
                        rep_df += len(cell_vals) - 1

                rep_var = (rep_ss / rep_df) if rep_df > 0 else None
                rep_std = math.sqrt(rep_var) if rep_var is not None else None
                reseat_var = _sample_variance(reseat_means) if len(reseat_means) >= 2 else None
                reseat_std = math.sqrt(reseat_var) if reseat_var is not None else None

                feat_stats[feat] = {
                    "mean": overall_mean,
                    "within_sensor_variance": total_var,
                    "within_sensor_std": total_std,
                    "repeatability_variance": rep_var,
                    "repeatability_std": rep_std,
                    "reseating_variation_variance": reseat_var,
                    "reseating_variation_std": reseat_std,
                }

            sensor_summaries.append(
                {
                    "sensor_id": sid,
                    "valid_observations": len(s_rows),
                    "valid_cycles": len(cycle_keys),
                    "reseat_count": len(reseat_keys),
                    "session_count": len(sessions),
                    "sessions": sessions,
                    "features": feat_stats,
                }
            )

        feature_pooled: Dict[str, Any] = {}
        for feat in THERMAL_FEATURES:
            df = pooled_within_df[feat]
            p_var = (pooled_within_ss[feat] / df) if df > 0 else None
            p_std = math.sqrt(p_var) if p_var is not None else None
            feature_pooled[feat] = {
                "pooled_within_sensor_variance": p_var,
                "pooled_within_sensor_std": p_std,
                "degrees_of_freedom": df,
            }

        return {
            "status": "ok" if any(f["degrees_of_freedom"] > 0 for f in feature_pooled.values()) else "insufficient_samples",
            "message": "Within-sensor variance analysis (including cycle repeatability and reseating variation).",
            "total_valid_observations": len(obs),
            "sensor_count": len(sensor_summaries),
            "cycle_group_count": len(by_cycle),
            "sensors": sensor_summaries,
            "reseat_groups": reseat_group_rows,
            "features": feature_pooled,
        }

    # ------------------------------------------------------------------ B. Between-sensor
    def analyze_between_sensor(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        include_synthetic: bool = False,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """B. Unbalanced one-way random-effects ANOVA between sensors for all 3 features."""
        obs = rows if rows is not None else self._fetch_pilot_frames(
            run_id=run_id,
            event_type=event_type,
            socket_id=socket_id,
            include_synthetic=include_synthetic,
            valid_only=True,
        )
        if not obs:
            return {
                "status": "empty",
                "message": "No valid pilot observations matched the filter criteria.",
                "sensor_count": 0,
                "total_valid_observations": 0,
                "estimator": "Unbalanced one-way random-effects ANOVA across sensor_id",
                "features": {
                    feat: {
                        "status": "empty",
                        "overall_mean": None,
                        "between_sensor_variance": None,
                        "within_sensor_variance": None,
                        "between_sensor_std": None,
                        "within_sensor_std": None,
                        "between_to_within_ratio": None,
                    }
                    for feat in THERMAL_FEATURES
                },
            }

        by_sensor: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in obs:
            by_sensor[str(r["sensor_id"])].append(r)

        sensor_ids = sorted(by_sensor.keys())
        k = len(sensor_ids)
        total_n = len(obs)

        features_out: Dict[str, Any] = {}
        for feat in THERMAL_FEATURES:
            all_vals = [float(r[feat]) for r in obs]
            grand_mean = float(_mean(all_vals))
            sensor_entries: List[Dict[str, Any]] = []
            sensor_means: List[float] = []
            counts: List[int] = []

            ss_within = 0.0
            df_within = 0
            for sid in sensor_ids:
                vals = [float(r[feat]) for r in by_sensor[sid]]
                mu = float(_mean(vals))
                var = _sample_variance(vals)
                sd = math.sqrt(var) if var is not None else None
                counts.append(len(vals))
                sensor_means.append(mu)
                if len(vals) >= 2:
                    ss_within += sum((x - mu) ** 2 for x in vals)
                    df_within += len(vals) - 1
                sensor_entries.append(
                    {
                        "sensor_id": sid,
                        "n": len(vals),
                        "mean": mu,
                        "sample_variance": var,
                        "sample_std": sd,
                    }
                )

            desc_var_means = _sample_variance(sensor_means) if k >= 2 else None
            ms_between: Optional[float] = None
            ms_within: Optional[float] = (ss_within / df_within) if df_within > 0 else None
            n0: Optional[float] = None
            sigma2_between: Optional[float] = None
            sigma_between: Optional[float] = None
            sigma_within: Optional[float] = math.sqrt(ms_within) if ms_within is not None else None
            ratio: Optional[float] = None
            feat_status = "insufficient_data"

            if k >= 2 and ms_within is not None:
                ss_between = sum(
                    entry["n"] * ((entry["mean"] - grand_mean) ** 2) for entry in sensor_entries
                )
                ms_between = ss_between / (k - 1)
                n0 = (total_n - (sum(c ** 2 for c in counts) / total_n)) / (k - 1)
                if n0 > 0:
                    sigma2_between = max(0.0, (ms_between - ms_within) / n0)
                    sigma_between = math.sqrt(sigma2_between)
                    if sigma_within is not None and sigma_within > 0:
                        ratio = sigma_between / sigma_within
                    feat_status = "ok"

            features_out[feat] = {
                "status": feat_status,
                "overall_mean": grand_mean,
                "sensor_means": sensor_entries,
                "descriptive_variance_of_sensor_means": desc_var_means,
                "ms_between": ms_between,
                "ms_within": ms_within,
                "effective_group_size_n0": n0,
                "between_sensor_variance": sigma2_between,
                "within_sensor_variance": ms_within,
                "between_sensor_std": sigma_between,
                "within_sensor_std": sigma_within,
                "between_to_within_ratio": ratio,
                "between_gt_within": (
                    sigma_between is not None
                    and sigma_within is not None
                    and sigma_between > sigma_within
                ),
            }

        overall_status = "ok" if k >= 2 and all(
            f["status"] == "ok" for f in features_out.values()
        ) else "insufficient_data"

        return {
            "status": overall_status,
            "message": (
                "Between-sensor variance components estimated via unbalanced one-way random-effects ANOVA."
                if overall_status == "ok"
                else "Insufficient sensor/cycle replication to estimate all between-sensor components."
            ),
            "sensor_count": k,
            "total_valid_observations": total_n,
            "estimator": "Unbalanced one-way random-effects ANOVA: sigma2_between = max(0, (MS_between - MS_within) / n0)",
            "assumptions": (
                "Assumes independent sensor random effects across sensor_id and pooled within-sensor "
                "error MS_within capturing cycle repeatability and reseating variation."
            ),
            "features": features_out,
        }

    # ------------------------------------------------------------------ C. Socket-swap
    def analyze_socket_swap(
        self,
        *,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        feature: str = "baseline_mohm",
        include_synthetic: bool = False,
        rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """C. Paired Socket B - Socket A comparison with session, reseat, and missing-pair tracking."""
        if feature not in THERMAL_FEATURES:
            raise ValueError(f"Unsupported feature {feature!r}; expected one of {THERMAL_FEATURES}")

        obs = rows if rows is not None else self._fetch_pilot_frames(
            run_id=run_id,
            event_type=event_type,
            include_synthetic=include_synthetic,
            valid_only=True,
        )
        if not obs:
            return {
                "status": "empty",
                "message": "No valid observations matched the filter criteria.",
                "feature": feature,
                "socket_count": 0,
                "socket_a": socket_a,
                "socket_b": socket_b,
                "difference_convention": "Socket B - Socket A",
                "sockets": [],
                "descriptive": {
                    "paired_count": 0,
                    "mean_paired_difference": None,
                    "std_paired_difference": None,
                    "variance_paired_difference": None,
                    "pairs": [],
                },
                "missing_count": 0,
                "missing_measurements": [],
            }

        by_socket: Dict[str, List[float]] = defaultdict(list)
        for r in obs:
            by_socket[str(r["socket_id"])].append(float(r[feature]))
        socket_summary = [
            {
                "socket_id": sk,
                "count": len(vals),
                "mean": _mean(vals),
                "sample_variance": _sample_variance(vals),
                "sample_std": _sample_std(vals),
            }
            for sk, vals in sorted(by_socket.items())
        ]

        available_sockets = sorted(by_socket.keys())
        socket_count = len(available_sockets)
        if socket_a is None or socket_b is None:
            if socket_count < 2:
                return {
                    "status": "insufficient_sockets",
                    "message": f"Need at least 2 distinct sockets for socket-swap (found {available_sockets}).",
                    "feature": feature,
                    "socket_count": socket_count,
                    "socket_a": available_sockets[0] if available_sockets else socket_a,
                    "socket_b": socket_b,
                    "difference_convention": "Socket B - Socket A",
                    "sockets": socket_summary,
                    "descriptive": {
                        "paired_count": 0,
                        "mean_paired_difference": None,
                        "std_paired_difference": None,
                        "variance_paired_difference": None,
                        "pairs": [],
                    },
                    "missing_count": 0,
                    "missing_measurements": [],
                }
            socket_a = socket_a or available_sockets[0]
            remaining = [s for s in available_sockets if s != socket_a]
            socket_b = socket_b or remaining[0]

        if socket_a == socket_b:
            return {
                "status": "invalid_sockets",
                "message": f"Socket A and Socket B must be distinct (got {socket_a!r}).",
                "feature": feature,
                "socket_count": socket_count,
                "socket_a": socket_a,
                "socket_b": socket_b,
                "difference_convention": "Socket B - Socket A",
                "sockets": socket_summary,
                "descriptive": {
                    "paired_count": 0,
                    "mean_paired_difference": None,
                    "std_paired_difference": None,
                    "variance_paired_difference": None,
                    "pairs": [],
                },
                "missing_count": 0,
                "missing_measurements": [],
            }

        by_sensor_socket: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
        for r in obs:
            sock = str(r["socket_id"])
            if sock in (socket_a, socket_b):
                by_sensor_socket[str(r["sensor_id"])][sock].append(r)

        pairs: List[SocketSwapPair] = []
        missing: List[Dict[str, Any]] = []

        for sid in sorted(by_sensor_socket.keys()):
            sock_map = by_sensor_socket[sid]
            rows_a = sock_map.get(socket_a, [])
            rows_b = sock_map.get(socket_b, [])
            if rows_a and rows_b:
                vals_a = [float(x[feature]) for x in rows_a]
                vals_b = [float(x[feature]) for x in rows_b]
                mean_a = float(_mean(vals_a))
                mean_b = float(_mean(vals_b))
                pairs.append(
                    SocketSwapPair(
                        sensor_id=sid,
                        device_id=int(rows_a[0]["device_id"]),
                        socket_a=socket_a,
                        socket_b=socket_b,
                        n_a=len(vals_a),
                        n_b=len(vals_b),
                        mean_a=mean_a,
                        mean_b=mean_b,
                        paired_difference=mean_b - mean_a,
                        sessions_a=sorted({str(x["session_id"]) for x in rows_a}),
                        sessions_b=sorted({str(x["session_id"]) for x in rows_b}),
                        reseats_a=sorted({str(x["reseat_id"]) for x in rows_a}),
                        reseats_b=sorted({str(x["reseat_id"]) for x in rows_b}),
                    )
                )
            else:
                present = [s for s in (socket_a, socket_b) if sock_map.get(s)]
                absent = [s for s in (socket_a, socket_b) if not sock_map.get(s)]
                missing.append(
                    {
                        "sensor_id": sid,
                        "present_sockets": present,
                        "missing_sockets": absent,
                        "observation_counts": {socket_a: len(rows_a), socket_b: len(rows_b)},
                    }
                )

        diffs = [p.paired_difference for p in pairs]
        mean_diff = _mean(diffs)
        var_diff = _sample_variance(diffs)
        std_diff = math.sqrt(var_diff) if var_diff is not None else None

        if not pairs:
            status = "no_complete_pairs"
            message = f"No sensors had valid measurements on both {socket_a} and {socket_b}."
        elif len(pairs) < 2:
            status = "insufficient_samples"
            message = f"Only 1 paired sensor found between {socket_a} and {socket_b}; need >= 2 pairs for SD."
        else:
            status = "ok"
            message = f"Socket-swap paired comparison completed for {socket_a} vs {socket_b}."

        return {
            "status": status,
            "message": message,
            "feature": feature,
            "socket_count": socket_count,
            "socket_a": socket_a,
            "socket_b": socket_b,
            "difference_convention": f"{socket_b} - {socket_a}",
            "sockets": socket_summary,
            "descriptive": {
                "paired_count": len(pairs),
                "mean_paired_difference": mean_diff,
                "std_paired_difference": std_diff,
                "variance_paired_difference": var_diff,
                "pairs": [asdict(p) for p in pairs],
            },
            "missing_count": len(missing),
            "missing_measurements": missing,
        }

    # ------------------------------------------------------------------ D. Invalid windows & dropout
    def analyze_dropouts_and_invalid_windows(
        self,
        *,
        run_id: Optional[str] = None,
        event_type: Optional[str] = None,
        socket_id: Optional[str] = None,
        include_synthetic: bool = False,
        attempted_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """D. Attempted-cycle denominator accounting for TS_POOR_FIT, TS_DROPOUT, and rejections."""
        rows = attempted_rows if attempted_rows is not None else self._fetch_pilot_attempted(
            run_id=run_id,
            event_type=event_type,
            socket_id=socket_id,
            include_synthetic=include_synthetic,
        )
        if not rows:
            return {
                "status": "empty",
                "total_attempted_windows": 0,
                "valid_windows": 0,
                "ts_poor_fit_count": 0,
                "ts_dropout_count": 0,
                "other_rejection_count": 0,
                "overall_dropout_rate": None,
                "overall_poor_fit_rate": None,
                "per_sensor": [],
            }

        by_sensor: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_sensor[str(r["sensor_id"])].append(r)

        per_sensor: List[Dict[str, Any]] = []
        total_attempted = len(rows)
        total_valid = 0
        total_poor_fit = 0
        total_dropout = 0
        total_other_rej = 0

        for sid in sorted(by_sensor.keys()):
            s_rows = by_sensor[sid]
            att = len(s_rows)
            val = sum(1 for r in s_rows if bool(r["accepted"]))
            poor = sum(1 for r in s_rows if bool(r["ts_poor_fit"]))
            drop = sum(1 for r in s_rows if bool(r["ts_dropout"]))
            other = sum(
                1
                for r in s_rows
                if not bool(r["accepted"]) and not bool(r["ts_poor_fit"]) and not bool(r["ts_dropout"])
            )
            total_valid += val
            total_poor_fit += poor
            total_dropout += drop
            total_other_rej += other
            per_sensor.append(
                {
                    "sensor_id": sid,
                    "attempted_windows": att,
                    "valid_windows": val,
                    "ts_poor_fit_count": poor,
                    "ts_dropout_count": drop,
                    "other_rejection_count": other,
                    "dropout_rate": drop / att if att > 0 else None,
                    "poor_fit_rate": poor / att if att > 0 else None,
                }
            )

        return {
            "status": "ok",
            "total_attempted_windows": total_attempted,
            "valid_windows": total_valid,
            "ts_poor_fit_count": total_poor_fit,
            "ts_dropout_count": total_dropout,
            "other_rejection_count": total_other_rej,
            "overall_dropout_rate": total_dropout / total_attempted if total_attempted > 0 else None,
            "overall_poor_fit_rate": total_poor_fit / total_attempted if total_attempted > 0 else None,
            "per_sensor": per_sensor,
        }

    # ------------------------------------------------------------------ 6 Dec Pilot Gate Evaluation
    def evaluate_pilot_gate(
        self,
        *,
        run_id: Optional[str] = None,
        socket_id: Optional[str] = None,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
        include_synthetic: bool = False,
    ) -> Dict[str, Any]:
        """Run full Pilot Go/No-Go evaluation returning PASS, FAIL, or INSUFFICIENT DATA."""
        valid_rows = self._fetch_pilot_frames(
            run_id=run_id,
            socket_id=socket_id,
            include_synthetic=include_synthetic,
            valid_only=True,
        )
        attempted_rows = self._fetch_pilot_attempted(
            run_id=run_id,
            socket_id=socket_id,
            include_synthetic=include_synthetic,
        )

        within = self.analyze_within_sensor(rows=valid_rows)
        between = self.analyze_between_sensor(rows=valid_rows)
        quality = self.analyze_dropouts_and_invalid_windows(attempted_rows=attempted_rows)

        # Mandatory Socket-Swap analysis evaluated across all 3 features on filtered observations
        swap_by_feature: Dict[str, Dict[str, Any]] = {
            feat: self.analyze_socket_swap(
                socket_a=socket_a,
                socket_b=socket_b,
                feature=feat,
                rows=valid_rows,
            )
            for feat in THERMAL_FEATURES
        }
        primary_swap = swap_by_feature["baseline_mohm"]

        # CHECK 1: >= 3 distinct sensors
        attempted_sensors = sorted({str(r["sensor_id"]) for r in attempted_rows})
        valid_sensors = sorted({str(r["sensor_id"]) for r in valid_rows})
        sensor_count = len(attempted_sensors) if attempted_sensors else len(valid_sensors)
        check1_status = "PASS" if sensor_count >= 3 else "INSUFFICIENT DATA"

        # CHECK 2: >= 20 attempted cycles per sensor
        per_sensor_attempted: Dict[str, int] = {}
        if attempted_rows:
            for item in quality["per_sensor"]:
                per_sensor_attempted[item["sensor_id"]] = int(item["attempted_windows"])
        else:
            for s in within["sensors"]:
                per_sensor_attempted[s["sensor_id"]] = int(s["valid_cycles"])

        min_cycles = min(per_sensor_attempted.values()) if per_sensor_attempted else 0
        check2_status = (
            "PASS"
            if sensor_count >= 3 and per_sensor_attempted and min_cycles >= 20
            else "INSUFFICIENT DATA"
        )

        # CHECK 3: Explicit reseating / multi-session evidence (>= 2 reseat/session states per sensor)
        sensor_reseat_counts = {
            s["sensor_id"]: int(s["reseat_count"]) for s in within["sensors"]
        }
        has_reseating = (
            bool(sensor_reseat_counts)
            and len(sensor_reseat_counts) >= 3
            and all(cnt >= 2 for cnt in sensor_reseat_counts.values())
        )
        check3_status = "PASS" if has_reseating else "INSUFFICIENT DATA"

        # CHECK 4: Feature completeness across all 3 thermal features
        complete_features = [
            feat
            for feat in THERMAL_FEATURES
            if between["features"][feat]["status"] == "ok"
            and between["features"][feat]["between_sensor_std"] is not None
            and between["features"][feat]["within_sensor_std"] is not None
        ]
        check4_status = "PASS" if len(complete_features) == len(THERMAL_FEATURES) else "INSUFFICIENT DATA"

        # CHECK 5: Between-sensor spread > Within-sensor spread for each thermal feature
        feature_spread_checks: Dict[str, Dict[str, Any]] = {}
        all_spread_measurable = check4_status == "PASS"
        spread_failures: List[str] = []
        for feat in THERMAL_FEATURES:
            f_data = between["features"][feat]
            b_std = f_data["between_sensor_std"]
            w_std = f_data["within_sensor_std"]
            ratio = f_data["between_to_within_ratio"]
            if b_std is None or w_std is None:
                f_status = "INSUFFICIENT DATA"
            elif b_std > w_std:
                f_status = "PASS"
            else:
                f_status = "FAIL"
                spread_failures.append(feat)
            feature_spread_checks[feat] = {
                "status": f_status,
                "between_sensor_std": b_std,
                "within_sensor_std": w_std,
                "ratio": ratio,
            }

        if not all_spread_measurable:
            check5_status = "INSUFFICIENT DATA"
        elif spread_failures:
            check5_status = "FAIL"
        else:
            check5_status = "PASS"

        # CHECK 6 (Mandatory): Socket-Swap Evidence & abs(mean_paired_difference) < between_sensor_std
        socket_count = primary_swap["socket_count"]
        paired_count = primary_swap["descriptive"]["paired_count"]
        missing_count = primary_swap["missing_count"]
        missing_measurements = primary_swap["missing_measurements"]

        swap_feature_checks: Dict[str, Dict[str, Any]] = {}
        swap_insufficient = False
        swap_failures: List[str] = []

        for feat in THERMAL_FEATURES:
            sw = swap_by_feature[feat]
            mean_diff = sw["descriptive"]["mean_paired_difference"]
            b_std = between["features"][feat]["between_sensor_std"]
            if (
                socket_count < 2
                or sw["status"] != "ok"
                or mean_diff is None
                or b_std is None
            ):
                st = "INSUFFICIENT DATA"
                swap_insufficient = True
                abs_diff = abs(mean_diff) if mean_diff is not None else None
                ratio_vs_between = None
            else:
                abs_diff = abs(mean_diff)
                ratio_vs_between = (abs_diff / b_std) if b_std > 0 else math.inf
                if abs_diff < b_std:
                    st = "PASS"
                else:
                    st = "FAIL"
                    swap_failures.append(feat)

            swap_feature_checks[feat] = {
                "status": st,
                "swap_analysis_status": sw["status"],
                "mean_paired_difference": mean_diff,
                "abs_mean_paired_difference": abs_diff,
                "between_sensor_std": b_std,
                "abs_diff_lt_between_std": st == "PASS",
                "diff_to_between_ratio": ratio_vs_between,
            }

        if socket_count < 2 or primary_swap["status"] != "ok" or swap_insufficient:
            check_swap_status = "INSUFFICIENT DATA"
        elif swap_failures:
            check_swap_status = "FAIL"
        else:
            check_swap_status = "PASS"

        # CHECK 7: Data quality reporting (no invented thresholds)
        check_quality_status = "REPORTED" if quality["total_attempted_windows"] > 0 else "INSUFFICIENT DATA"

        # Final Pilot Gate decision rule:
        # Sufficiency prerequisites (Checks 1..4 and socket-swap availability) must be met before PASS/FAIL.
        sufficiency_checks = (
            check1_status,
            check2_status,
            check3_status,
            check4_status,
        )
        if any(st == "INSUFFICIENT DATA" for st in sufficiency_checks) or check_swap_status == "INSUFFICIENT DATA":
            decision = "INSUFFICIENT DATA"
        elif check5_status == "FAIL" or check_swap_status == "FAIL":
            decision = "FAIL"
        elif all(st == "PASS" for st in (*sufficiency_checks, check5_status, check_swap_status)):
            decision = "PASS"
        else:
            decision = "INSUFFICIENT DATA"

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "origin_mode": "SYNTHETIC_SIMULATION" if include_synthetic else "PHYSICAL_BOARD_ONLY",
            "include_synthetic": include_synthetic,
            "filters": {
                "run_id": run_id or "ALL",
                "socket_id": socket_id or "ALL",
                "socket_a": primary_swap.get("socket_a"),
                "socket_b": primary_swap.get("socket_b"),
            },
            "pilot_gate_decision": decision,
            "checks": {
                "check_1_sensor_count": {
                    "status": check1_status,
                    "required": ">= 3 distinct sensors",
                    "observed_count": sensor_count,
                    "sensors": attempted_sensors or valid_sensors,
                },
                "check_2_cycle_count": {
                    "status": check2_status,
                    "required": ">= 20 attempted cycles per sensor",
                    "min_cycles_observed": min_cycles,
                    "per_sensor_attempted": per_sensor_attempted,
                },
                "check_3_reseating": {
                    "status": check3_status,
                    "required": ">= 2 distinct reseat/session groups per sensor",
                    "per_sensor_reseat_counts": sensor_reseat_counts,
                },
                "check_4_feature_completeness": {
                    "status": check4_status,
                    "required": list(THERMAL_FEATURES),
                    "complete_features": complete_features,
                },
                "check_5_between_vs_within_spread": {
                    "status": check5_status,
                    "required": "Between-sensor std > Within-sensor std for all 3 thermal features",
                    "features": feature_spread_checks,
                },
                "check_socket_swap": {
                    "status": check_swap_status,
                    "required": ">= 2 sockets, status=ok, abs(mean_paired_difference) < between_sensor_std for all 3 features",
                    "socket_count": socket_count,
                    "socket_a": primary_swap.get("socket_a"),
                    "socket_b": primary_swap.get("socket_b"),
                    "paired_sensors_count": paired_count,
                    "missing_pairs_count": missing_count,
                    "missing_measurements": missing_measurements,
                    "features": swap_feature_checks,
                },
                "check_6_data_quality": {
                    "status": check_quality_status,
                    "note": "Reported descriptively without invented acceptance thresholds.",
                    "summary": quality,
                },
            },
            "within_sensor": within,
            "between_socket_swap": primary_swap,
            "socket_swap_by_feature": swap_by_feature,
            "between_sensor": between,
            "quality": quality,
        }

    @staticmethod
    def _fmt(val: Optional[float], digits: int = 4) -> str:
        if val is None:
            return "N/A"
        return f"{val:.{digits}f}"

    @classmethod
    def format_pilot_gate_report(cls, report: Dict[str, Any]) -> str:
        """Render complete Pilot Gate + 3-feature variance + socket-swap + dropout report."""
        f = report["filters"]
        checks = report["checks"]
        within = report["within_sensor"]
        between = report["between_sensor"]
        swap = report["between_socket_swap"]
        swap_chk = checks["check_socket_swap"]
        qual = report["quality"]

        origin_banner = (
            "SYNTHETIC SIMULATION (Software/PC-only — NOT physical hardware evidence)"
            if report["include_synthetic"]
            else "PHYSICAL BOARD ONLY (TS_SYNTHETIC frames strictly excluded)"
        )

        lines: List[str] = [
            "# ThermoSeal Pilot Variance & 6 December Go/No-Go Gate Report",
            "",
            f"- **PILOT GATE DECISION:** `{report['pilot_gate_decision']}`",
            f"- **Data Origin Scope:** {origin_banner}",
            f"- **Generated At (UTC):** {report['generated_at']}",
            f"- **Filters:** `run_id={f['run_id']}`, `socket_id={f['socket_id']}`",
            "",
            "---",
            "",
            "## Pilot Gate Checklist",
            "",
            "| Check | Requirement | Status | Details |",
            "| --- | --- | --- | --- |",
            f"| 1. Sensor Count | >= 3 distinct sensors | **{checks['check_1_sensor_count']['status']}** | Observed={checks['check_1_sensor_count']['observed_count']} ({', '.join(checks['check_1_sensor_count']['sensors']) or 'none'}) |",
            f"| 2. Cycle Count | >= 20 attempted cycles/sensor | **{checks['check_2_cycle_count']['status']}** | Min cycles/sensor={checks['check_2_cycle_count']['min_cycles_observed']} |",
            f"| 3. Reseating | >= 2 reseats/sessions per sensor | **{checks['check_3_reseating']['status']}** | Per-sensor reseats={json.dumps(checks['check_3_reseating']['per_sensor_reseat_counts'])} |",
            f"| 4. Feature Completeness | All 3 thermal features estimable | **{checks['check_4_feature_completeness']['status']}** | Complete={len(checks['check_4_feature_completeness']['complete_features'])}/3 |",
            f"| 5. Between > Within Spread | Between SD > Within SD (all 3 features) | **{checks['check_5_between_vs_within_spread']['status']}** | See feature table below |",
            f"| 6. Socket-Swap Check | >=2 sockets, status=ok, \\|diff\\| < between SD | **{swap_chk['status']}** | Sockets={swap_chk['socket_count']}, Paired={swap_chk['paired_sensors_count']}, Missing={swap_chk['missing_pairs_count']} |",
            f"| 7. Data Quality | Dropout & poor-fit rates reported | **{checks['check_6_data_quality']['status']}** | Attempted={qual['total_attempted_windows']}, Valid={qual['valid_windows']}, Dropout={cls._fmt(qual['overall_dropout_rate'])} |",
            "",
            "---",
            "",
            "## SOCKET-SWAP CHECK",
            f"- **Status:** `{swap_chk['status']}`",
            f"- **Number of Sockets:** `{swap_chk['socket_count']}` (`{swap_chk.get('socket_a')}` vs `{swap_chk.get('socket_b')}`)",
            f"- **Number of Paired Sensors:** `{swap_chk['paired_sensors_count']}`",
            f"- **Number of Missing Pairs:** `{swap_chk['missing_pairs_count']}`",
            "",
            "| Feature | Mean Paired Diff (B - A) | |Mean Paired Diff| | Between-Sensor SD | |Diff| < Between SD | Status |",
            "| --- | ---: | ---: | ---: | --- | --- |",
        ]

        for feat in THERMAL_FEATURES:
            sf = swap_chk["features"][feat]
            lines.append(
                f"| `{feat}` | {cls._fmt(sf['mean_paired_difference'], 4)} | "
                f"{cls._fmt(sf['abs_mean_paired_difference'], 4)} | "
                f"{cls._fmt(sf['between_sensor_std'], 4)} | "
                f"{sf['abs_diff_lt_between_std']} | **{sf['status']}** |"
            )

        if swap_chk["missing_measurements"]:
            lines.append("")
            lines.append("### Missing Socket Pairs")
            for m in swap_chk["missing_measurements"]:
                lines.append(
                    f"- `{m['sensor_id']}`: present={m['present_sockets']}, missing={m['missing_sockets']}, counts={json.dumps(m['observation_counts'])}"
                )

        lines.extend(
            [
                "",
                "---",
                "",
                "## Between-Sensor vs Within-Sensor Analysis (Unbalanced Random-Effects ANOVA)",
                f"- **Estimator:** `{between['estimator']}`",
                f"- **Assumptions:** {between.get('assumptions', 'N/A')}",
                "",
                "| Feature | Overall Mean | Between-Sensor SD | Within-Sensor SD | Between/Within Ratio | Gate Check |",
                "| --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )

        c5 = checks["check_5_between_vs_within_spread"]["features"]
        for feat in THERMAL_FEATURES:
            fd = between["features"][feat]
            c5f = c5[feat]
            lines.append(
                f"| `{feat}` | {cls._fmt(fd['overall_mean'], 2)} | "
                f"{cls._fmt(fd['between_sensor_std'], 4)} | {cls._fmt(fd['within_sensor_std'], 4)} | "
                f"{cls._fmt(fd['between_to_within_ratio'], 3)} | **{c5f['status']}** |"
            )

        lines.extend(
            [
                "",
                "---",
                "",
                "## Within-Sensor Repeatability & Reseating Summary",
                "",
                "| Sensor | Valid Cycles | Reseats | Baseline Mean (mOhm) | Baseline Within SD | Baseline Reseat SD | Gain Mean | Gain Within SD | Tau Mean (ms) | Tau Within SD |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        if within["sensors"]:
            for s in within["sensors"]:
                fb = s["features"]["baseline_mohm"]
                fg = s["features"]["gain_mohm_per_mw"]
                ft = s["features"]["tau_ms"]
                lines.append(
                    f"| {s['sensor_id']} | {s['valid_cycles']} | {s['reseat_count']} | "
                    f"{cls._fmt(fb['mean'], 2)} | {cls._fmt(fb['within_sensor_std'], 3)} | {cls._fmt(fb['reseating_variation_std'], 3)} | "
                    f"{cls._fmt(fg['mean'], 2)} | {cls._fmt(fg['within_sensor_std'], 3)} | "
                    f"{cls._fmt(ft['mean'], 2)} | {cls._fmt(ft['within_sensor_std'], 3)} |"
                )
        else:
            lines.append("| (none) | 0 | 0 | N/A | N/A | N/A | N/A | N/A | N/A | N/A |")

        lines.extend(
            [
                "",
                "---",
                "",
                "## Per-Sensor Attempted Denominator & Dropout / Poor-Fit Accounting",
                "",
                "| Sensor | Attempted | Valid | TS_POOR_FIT | TS_DROPOUT | Other Rejects | Poor-Fit Rate | Dropout Rate |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        if qual["per_sensor"]:
            for ps in qual["per_sensor"]:
                lines.append(
                    f"| {ps['sensor_id']} | {ps['attempted_windows']} | {ps['valid_windows']} | "
                    f"{ps['ts_poor_fit_count']} | {ps['ts_dropout_count']} | {ps['other_rejection_count']} | "
                    f"{cls._fmt(ps['poor_fit_rate'], 4)} | {cls._fmt(ps['dropout_rate'], 4)} |"
                )
        else:
            lines.append("| (none) | 0 | 0 | 0 | 0 | 0 | N/A | N/A |")

        lines.extend(
            [
                "",
                "---",
                "",
                f"## Socket-Swap Paired Details ({swap.get('socket_a')} vs {swap.get('socket_b')}, Feature=`{swap.get('feature')}`)",
                f"- **Status:** {swap['status']} — {swap['message']}",
                f"- **Paired Count:** {swap['descriptive']['paired_count']} | "
                f"**Mean Paired Diff ({swap.get('difference_convention')}):** `{cls._fmt(swap['descriptive']['mean_paired_difference'], 4)}` | "
                f"**SD of Diffs:** `{cls._fmt(swap['descriptive']['std_paired_difference'], 4)}`",
                "",
                "| Sensor | N (A) | N (B) | Mean (A) | Mean (B) | Paired Diff (B - A) | Sessions | Reseats |",
                "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |",
            ]
        )
        pairs = swap["descriptive"]["pairs"]
        if pairs:
            for p in pairs:
                sess_str = ",".join(sorted(set(p["sessions_a"]) | set(p["sessions_b"])))
                res_str = ",".join(sorted(set(p["reseats_a"]) | set(p["reseats_b"])))
                lines.append(
                    f"| {p['sensor_id']} | {p['n_a']} | {p['n_b']} | "
                    f"{cls._fmt(p['mean_a'], 2)} | {cls._fmt(p['mean_b'], 2)} | "
                    f"{cls._fmt(p['paired_difference'], 3)} | {sess_str} | {res_str} |"
                )
        else:
            lines.append("| (none) | 0 | 0 | N/A | N/A | N/A | - | - |")

        return "\n".join(lines) + "\n"

    def export_report(
        self,
        output_path: Path | str,
        *,
        run_id: Optional[str] = None,
        socket_id: Optional[str] = None,
        socket_a: Optional[str] = None,
        socket_b: Optional[str] = None,
        include_synthetic: bool = False,
        also_json: bool = True,
    ) -> Tuple[Path, Optional[Path], Dict[str, Any]]:
        """Run Pilot Gate evaluation and export Markdown + optional JSON reports."""
        report = self.evaluate_pilot_gate(
            run_id=run_id,
            socket_id=socket_id,
            socket_a=socket_a,
            socket_b=socket_b,
            include_synthetic=include_synthetic,
        )
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(self.format_pilot_gate_report(report), encoding="utf-8")

        json_path: Optional[Path] = None
        if also_json:
            json_path = dest.with_suffix(".json")
            json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return dest, json_path, report

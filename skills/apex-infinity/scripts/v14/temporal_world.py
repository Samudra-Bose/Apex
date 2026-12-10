"""V14 Domain 1: Temporal World-State Intelligence, Provenance & Consistency."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, has_secret_text, opt_str, req_str, strict_bool

EPISTEMIC_STATE_KINDS = ("observed", "inferred", "assumed", "predicted", "simulated")
MAX_WORLD_ENTITIES = 256


def _parse_iso_ts(raw: str, field: str) -> datetime:
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{field} must be valid ISO-8601 timestamp") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def evaluate_temporal_world_state(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Build or validate task-scoped temporal world states preserving audit history and epistemic separations."""
    if not isinstance(spec, dict):
        raise ValueError("temporal world-state spec must be a JSON object")

    action = opt_str(spec, "action", "snapshot").lower()
    if action not in ("snapshot", "validate", "reconstruct"):
        raise ValueError(f"invalid temporal action {action!r}")

    task_id = req_str(spec, "task_id")
    if has_secret_text(task_id) or any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected", "history_preserved": True}

    now_raw = opt_str(spec, "reference_time", "2026-12-09T12:00:00Z")
    ref_dt = _parse_iso_ts(now_raw, "reference_time")
    max_stale_s = finite_float(spec, "max_freshness_s", 3600.0)
    if max_stale_s <= 0.0:
        raise ValueError("max_freshness_s must be > 0.0")

    if action == "reconstruct":
        history = spec.get("history", [])
        if not isinstance(history, list) or not history:
            raise ValueError("history must be a non-empty list for reconstruct")
        if len(history) > MAX_WORLD_ENTITIES:
            return {"valid": False, "error": f"task_scoped_projection_limit_exceeded:{len(history)}>{MAX_WORLD_ENTITIES}", "history_preserved": True}

        parsed_items: List[tuple[str, int, Any, Dict[str, Any]]] = []
        for item in history:
            if not isinstance(item, dict):
                raise ValueError("each history entry must be an object")
            sid = req_str(item, "state_id")
            ent = req_str(item, "entity")
            ekind = req_str(item, "epistemic_class").lower()
            if ekind not in EPISTEMIC_STATE_KINDS:
                raise ValueError(f"invalid epistemic_class {ekind!r}")
            ts = _parse_iso_ts(req_str(item, "observed_at"), "observed_at").astimezone(timezone.utc)
            ver = item.get("version", 1)
            if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
                raise ValueError("version must be an int >= 1")
            parsed_items.append((ent, ver, ts, {
                "state_id": sid,
                "entity": ent,
                "epistemic_class": ekind,
                "observed_at": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "version": ver,
                "attributes": item.get("attributes", {}),
            }))
        parsed_items.sort(key=lambda x: (x[0], x[1], x[2]))

        ordered: List[Dict[str, Any]] = []
        observed_list: List[Dict[str, Any]] = []
        inferred_list: List[Dict[str, Any]] = []
        assumed_list: List[Dict[str, Any]] = []
        predicted_list: List[Dict[str, Any]] = []
        simulated_list: List[Dict[str, Any]] = []
        issues: List[str] = []
        seen_versions: Dict[str, int] = {}
        seen_observed: Set[str] = set()

        for ent, ver, _ts, rec in parsed_items:
            ekind = rec["epistemic_class"]
            if ent in seen_versions and ver <= seen_versions[ent]:
                issues.append(f"non_monotonic_version_or_overwrite_attempt:{ent}:{ver}<={seen_versions[ent]}")
            if ent in seen_observed and ekind in ("predicted", "simulated", "assumed"):
                issues.append(f"invalid_downgrade_or_overwrite:{ent}:observed->{ekind}")
            seen_versions[ent] = max(seen_versions.get(ent, 0), ver)
            if ekind == "observed":
                seen_observed.add(ent)
            ordered.append(rec)
            {"observed": observed_list, "inferred": inferred_list, "assumed": assumed_list, "predicted": predicted_list, "simulated": simulated_list}[ekind].append(rec)

        real_states = [r for r in ordered if r["epistemic_class"] in ("observed", "inferred", "assumed")]
        deltas: List[Dict[str, Any]] = []
        last_by_ent: Dict[str, Dict[str, Any]] = {}
        for rs in real_states:
            ent = rs["entity"]
            if ent in last_by_ent:
                deltas.append({
                    "from_state_id": last_by_ent[ent]["state_id"],
                    "to_state_id": rs["state_id"],
                    "entity": ent,
                })
            last_by_ent[ent] = rs

        return {
            "valid": len(issues) == 0,
            "task_id": task_id,
            "initial_state": real_states[0] if real_states else ordered[0],
            "previous_state": real_states[-2] if len(real_states) >= 2 else None,
            "current_known_state": observed_list[-1] if observed_list else (real_states[-1] if real_states else None),
            "state_deltas": deltas,
            "predicted_future_states": predicted_list,
            "simulated_states": simulated_list,
            "observed_count": len(observed_list),
            "inferred_count": len(inferred_list),
            "assumed_count": len(assumed_list),
            "consistency_issues": issues,
            "history_preserved": True,
            "task_scoped_ephemeral": True,
            **({"error": issues[0]} if issues else {}),
        }

    # snapshot / validate single state or update transition
    entity = req_str(spec, "entity")
    ekind = opt_str(spec, "epistemic_class", "observed").lower()
    if ekind not in EPISTEMIC_STATE_KINDS:
        raise ValueError(f"invalid epistemic_class {ekind!r}")
    obs_raw = req_str(spec, "observed_at")
    obs_dt = _parse_iso_ts(obs_raw, "observed_at").astimezone(timezone.utc)
    ref_dt = ref_dt.astimezone(timezone.utc)
    valid_until_raw = opt_str(spec, "valid_until", "")
    valid_until_dt = _parse_iso_ts(valid_until_raw, "valid_until").astimezone(timezone.utc) if valid_until_raw else None

    rel = finite_float(spec, "source_reliability", 0.9 if ekind == "observed" else 0.5)
    if not (0.0 <= rel <= 1.0):
        raise ValueError("source_reliability must be in [0.0, 1.0]")
    conf_raw = spec.get("confidence")
    if conf_raw is not None:
        cval = finite_float(spec, "confidence", 0.0)
        if not (0.0 <= cval <= 1.0):
            raise ValueError("confidence must be in [0.0, 1.0]")
    else:
        cval = None

    ver = spec.get("version", 1)
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
        raise ValueError("version must be an int >= 1")
    attrs = spec.get("attributes", {})
    if not isinstance(attrs, dict):
        raise ValueError("attributes must be a JSON object")
    if len(attrs) > MAX_WORLD_ENTITIES:
        return {"valid": False, "error": "task_scoped_attribute_limit_exceeded", "history_preserved": True}

    supp = spec.get("supporting_evidence", [])
    contra = spec.get("contradicting_evidence", [])
    if not isinstance(supp, list) or not all(isinstance(x, str) for x in supp):
        raise ValueError("supporting_evidence must be a list of strings")
    if not isinstance(contra, list) or not all(isinstance(x, str) for x in contra):
        raise ValueError("contradicting_evidence must be a list of strings")
    if any(has_secret_text(x) for x in supp + contra):
        return {"valid": False, "error": "secret_rejected", "history_preserved": True}

    issues: List[str] = []
    age_s = (ref_dt - obs_dt).total_seconds()
    future_bad = (ekind in ("observed", "inferred")) and (age_s < -60.0)
    fresh = (not future_bad) and (age_s <= max_stale_s) and (valid_until_dt is None or ref_dt <= valid_until_dt)
    if future_bad:
        issues.append("future_observation_timestamp_exceeds_reference_time")
    elif not fresh:
        issues.append("stale_world_state_exceeded_freshness_or_valid_until")
    if contra:
        issues.append(f"contradictory_state_evidence:{len(contra)}")

    missing_deps = spec.get("required_dependencies", [])
    if not isinstance(missing_deps, list) or not all(isinstance(dep, str) and dep.strip() for dep in missing_deps):
        raise ValueError("required_dependencies must be a list of non-empty strings")

    prev = spec.get("previous_state")
    prev_id = opt_str(spec, "previous_state_id", "")
    if prev is not None:
        if not isinstance(prev, dict):
            raise ValueError("previous_state must be a JSON object")
        prev_id = opt_str(prev, "state_id", prev_id)
        pver = prev.get("version", 0)
        if not isinstance(pver, int) or isinstance(pver, bool) or ver <= pver:
            issues.append(f"non_monotonic_version:{ver}<={pver}")
        pekind = opt_str(prev, "epistemic_class", "").lower()
        if pekind == "observed" and ekind in ("predicted", "simulated", "assumed"):
            issues.append(f"invalid_downgrade_or_overwrite:{pekind}->{ekind}")
        elif strict_bool(spec, "entity_previously_observed", False) and ekind in ("predicted", "simulated", "assumed"):
            issues.append(f"invalid_downgrade_or_overwrite:observed->{ekind}")
        for dep in missing_deps:
            if dep not in attrs:
                issues.append(f"missing_dependency_in_state:{dep}")
        if strict_bool(spec, "unverified_external_change", False):
            issues.append("unverified_external_state_change_detected")
    else:
        for dep in missing_deps:
            if dep not in attrs:
                issues.append(f"missing_dependency_in_state:{dep}")

    sid = opt_str(spec, "state_id", f"ws_{hashlib.sha256(f'{task_id}:{entity}:{ver}'.encode('utf-8')).hexdigest()[:10]}")
    ok = len(issues) == 0
    return {
        "valid": ok,
        "state_id": sid,
        "task_id": task_id,
        "entity": entity,
        "epistemic_class": ekind,
        "observed_at": obs_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "valid_until": valid_until_dt.strftime("%Y-%m-%dT%H:%M:%SZ") if valid_until_dt else None,
        "source_reliability": round(rel, 4),
        "confidence": round(cval, 4) if cval is not None else None,
        "version": ver,
        "previous_state_id": prev_id or None,
        "fresh": fresh,
        "age_seconds": round(age_s, 3),
        "attributes": attrs,
        "supporting_evidence": supp,
        "contradicting_evidence": contra,
        "consistency_issues": issues,
        "history_preserved": True,
        "task_scoped_ephemeral": True,
        **({"error": issues[0]} if issues else {}),
    }

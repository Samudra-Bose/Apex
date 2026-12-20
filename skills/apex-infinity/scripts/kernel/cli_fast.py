"""Lightweight subparser builders for high-frequency apex-kernel fast commands."""

from __future__ import annotations

import importlib

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple


from kernel.fsm_defs import AUTH_TRANSITIONS, TASK_TRANSITIONS

FAST_KERNEL_CMDS = frozenset({"fsm", "auth-fsm", "contract", "taskspec", "policy-matrix"})


def _lazy_fast(fn_name: str) -> Callable[[Any], int]:
    def _dispatch(args: Any) -> int:
        return int(getattr(importlib.import_module("kernel.fast_ops"), fn_name)(args))

    return _dispatch


def build_fast_kernel_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    """Return minimal subparser builders for high-frequency kernel fast-path commands."""

    def _b_fsm(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--from", dest="current", required=True, choices=sorted(TASK_TRANSITIONS.keys()))
        sp.add_argument("--to", dest="next", required=True, choices=sorted(TASK_TRANSITIONS.keys()))
        sp.add_argument("--criteria-met", action="store_true")
        sp.add_argument("--evidence-verified", action="store_true")
        sp.add_argument("--blockers-clear", action="store_true")
        sp.add_argument("--reason", default="unspecified")
        sp.set_defaults(func=_lazy_fast("cmd_fsm"))

    def _b_auth_fsm(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--from", dest="current", required=True, choices=sorted(AUTH_TRANSITIONS.keys()))
        sp.add_argument("--to", dest="next", required=True, choices=sorted(AUTH_TRANSITIONS.keys()))
        sp.add_argument("--operation", required=True)
        sp.add_argument("--target", required=True)
        sp.add_argument("--scope", required=True)
        sp.add_argument("--approved-digest", default="")
        sp.set_defaults(func=_lazy_fast("cmd_auth_fsm"))

    def _b_contract(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--dir", default=".")
        sp.add_argument("--task-id", default="")
        sp.add_argument("--objective", required=True)
        sp.add_argument("--deliverables", default="", help="Comma-separated deliverables")
        sp.add_argument("--non-goals", default="", help="Comma-separated non-goals")
        sp.add_argument("--tier", default="Coordinated", choices=["Direct", "Focused", "Coordinated", "Intensive"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.set_defaults(func=_lazy_fast("cmd_contract"))

    def _b_policy_matrix(sp: Any, _s: Optional[str]) -> None:
        sp.set_defaults(func=_lazy_fast("cmd_policy_matrix"))

    return {
        "fsm": ("Validate Task Lifecycle transition", _b_fsm),
        "auth-fsm": ("Validate Operation Authorization transition (non-enforcing)", _b_auth_fsm),
        "contract": ("Compile a versioned TaskSpec JSON", _b_contract),
        "taskspec": ("Compile a versioned TaskSpec JSON", _b_contract),
        "policy-matrix": ("Print enforcement vs validation coverage matrix", _b_policy_matrix),
    }

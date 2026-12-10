# APEX INFINITY — Layered Memory, Cross-Conversation Learning, Playbooks & ML

## 1. Skill-Local Cross-Conversation Learning & Playbooks (`scripts/apex-learn.py`)
Stored privately in `state/learning/learning.db` (`0700`/`0600`). Runs via single-shot `apex-cetie.py settle` (`after-action`, or `--no-lesson` if none justified) and retrieves at startup (`preflight` / `retrieve`, `?mode=ro`).
- **Nine Canonical Categories** (`4` logical stores): `semantic | procedural | reasoning | epistemic | strategic | predictive | metacognitive | operational | efficiency` (plus compatibility aliases).
- **12-Stage Privacy-Filtered Pipeline**: Blocks paths, filenames, project terms, UUIDs, transcripts, and secrets; admits provisional candidates at `support=1`, consolidates on independent corroboration, tracks `learning_effectiveness` (`retrieval-eval`) & full `learning_provenance` (`provenance`), and auto-retires on negative transfer (`evaluate`, `delta < -0.05`).
- **Cognitive Playbooks (`playbook discover|validate|promote|compose|retire|match`)**: Lifecycle `DISCOVERED -> CANDIDATE -> VALIDATED -> ACTIVE -> REVISED | RETIRED` requiring `>= 2` validations + `--approve`; `playbook compose` merges non-retired parents with duplicate-step removal, DFS cycle detection across `playbook_edges`, and `can_expand_authority: false`.

## 2. Task Memory (`apex-journal.py`), Shadow ML & Meta-Governor (`apex-ml.py`)
- Task memory (`perceptual..predictive`, FTS5 BM25) and ML telemetry remain isolated in `$XDG_STATE_HOME/apex/journal.db`.
- Shadow ML (`L0 -> L2 -> L4`, `auto_promote: false`) tracks `learning_outcomes` (including `cetie settle --skills-used`), calibration/ECE/abstention (`calibrate`), `capability-frontier` + OOD checks, and proposal-only `meta-govern` recommendations without altering model weights or kernel security.

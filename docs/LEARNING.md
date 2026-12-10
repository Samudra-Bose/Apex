# Persistent Learning, Transfer & Calibration

APEX INFINITY improves reusable procedures and method selection across explicit invocations without fine-tuning underlying LLM weights.

## Two-Store Separation: Experiences vs. Generalized Lessons

1. **`invocation_experiences` (`scripts/apex-learn.py record_experience`)**:
   - Captures compact metadata for `success`, `partial`, `failure`, `blocked`, and `recovered` outcomes (profile, objective category, reasoning method, strategy, failure taxonomy, estimated tokens, verified quality, domain, provenance).
   - Wired directly into `apex-cetie.py settle --record-experience` (or when `--learn-db` / `--applied-learn-ids` are passed).
   - Setting `--no-lesson` skips `learnings` without dropping the experience record, preventing spurious one-off universal rules.
2. **`learnings` & `learnings_fts` (`record_after_action`)**:
   - First observation enters only as `eval_status="candidate"` (`single_observation_global_law_blocked=True`).
   - Subsequent independent corroboration promotes to `"admitted"` and makes it retrievable by default `retrieve` and `preflight` calls.
   - Contradictory observations penalize confidence or retire invalidated lessons.

## Precision-Ranked Retrieval (`retrieve_learnings`)

Retrieval combines SQLite FTS5 BM25 matching with composite Python re-ranking:
- Exact contiguous phrase hits (`+3.0`), query token coverage (`+2.8 * ratio`), normalized BM25 score (`+0.25 * score`), confidence, and empirical `learning_effectiveness.usefulness_score`.
- Optional `--context` matches against lesson `applicability` (`+1.5` weighted overlap boost, `-1.2` mismatch penalty).
- Excludes retired rules and heavily harmful records (`harmful_count >= 2`), while demoting contradicted and stale lessons below clean entries.
- Enforces `--token-budget` truncation without cutting mandatory error structures.

## Cross-Context Transfer & Negative-Transfer Containment

`apex-learn.py experience transfer-eval`:
- Requires distinct `source_domain` and `target_domain`.
- Returns `INSUFFICIENT_SAMPLE` (`statistical_significance_claimed=False`) when `sample_size < 3`.
- Detects negative transfer (`transfer_rate < baseline_rate - 0.05`) -> marks `NEGATIVE_TRANSFER_ROLLED_BACK`, disables transfer eligibility, and retires linked `learnings`.

## Empirical-Bayes Prediction Calibration (`scripts/apex-ml.py`)

`cmd_predict_method recommend` defines:
- `prediction_residual = predicted_score - actual_score` (`positive` = optimism bias; `negative` = pessimism bias).
- Applies shrinkage `w = n / (n + 4.0)` (`recalibrated = clamp(avg_pred - w * mean_residual)`), flags `small_sample_damped = (n < 3)`, reports `residual_std_error`, detects drift, and labels scope honestly as `mean_signed_bias_only_not_full_probabilistic`.

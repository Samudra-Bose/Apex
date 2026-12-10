# Licensing Decision Record

**Status:** Pending owner approval (`PUBLIC_READY_PENDING_LICENSE`)

## 1. Upstream Audit Findings

Inspection of the authoritative APEX INFINITY source tree showed:
- No pre-existing `LICENSE`, `COPYING`, or `SPDX-License-Identifier` headers.
- All Python modules under `scripts/` depend exclusively on the Python standard library, with optional runtime integration for `tiktoken` (not bundled; imported via `try ... except ImportError`).
- Documentation, schemas, tests, and local role specifications are repository-native files.

Per strict legal/release discipline, no open-source license or fabricated copyright notice was assigned automatically.

## 2. Candidate License Options

| Option | Key Characteristics | Patents Grant | Trademark Protection | Implications for APEX INFINITY |
| :--- | :--- | :---: | :---: | :--- |
| **MIT License** | Short permissive license allowing commercial/private reuse with attribution + disclaimer | No explicit grant | No | Minimal friction for ecosystem adoption and skill remixing |
| **Apache License 2.0** | Permissive license with explicit patent grant/retaliation and NOTICE retention | Yes | Yes | Strong fit if enterprise adopters or patent clarity matter |
| **BSD 3-Clause** | Permissive; bars using contributor names for endorsement without permission | No | Endorsement clause | Clean academic/research compatibility |
| **All Rights Reserved / Source-Available** | Code visible/inspectable only; no open-source redistribution rights | No | N/A | Use only if repository should remain non-OSS |

## 3. Owner Checklist Before Publication

1. Confirm copyright holder name(s) and year(s).
2. Choose one license above (or consult legal counsel for dual/custom terms).
3. Replace `LICENSE` with the official license text and update `license:` in `CITATION.cff` and `README.md`.
4. Tag an initial release commit only after license approval is merged.

# Licensing Decision Record

**Status:** Provenance Audit Passed — MIT License Prepared (Pending Explicit Owner Sign-Off on `LICENSE`)

---

## 1. Provenance & Dependency Audit Results

1. **Copyright Ownership & Contributor Provenance**:
   - Full `git log` inspection of `Samudra-Bose/Apex` confirms all commits are authored by `Samudra-Bose <samudrabose7@gmail.com>`.
   - No external third-party contributor PRs or unattributed code drops exist in the repository history.
2. **Runtime & Dependency Compatibility**:
   - All Python modules under `skills/apex-infinity/scripts/` use **only the Python 3.10+ standard library** and **SQLite FTS5** (with an optional `try ... except ImportError` hook for `tiktoken`, which is not bundled).
   - No third-party npm, PyPI, or binary dependencies are bundled in the repository.
3. **Visual, Web & Documentation Assets**:
   - All documentation, SVG diagrams (`docs/assets/*.svg`), and the interactive showcase (`docs/index.html`, `docs/showcase/*`) are repository-native works with zero external fonts, trackers, or third-party scripts.
4. **Existing Notices**:
   - No conflicting `COPYING`, `NOTICE`, or third-party `SPDX-License-Identifier` headers exist in the tree.

---

## 2. Recommendation: Single MIT License

A single **MIT License** is recommended over dual licensing:
- Minimal friction for coding-agent ecosystems (`npx skills add`) and open-source contributors.
- Clean compatibility with Python stdlib distribution and zero external dependency conflicts.
- No commercial/proprietary dual-license requirement is indicated in the repository.

---

## 3. Prepared MIT License Text (Ready for Owner Approval)

Once approved by the project owner, replace [`LICENSE`](LICENSE) with the text below and update `license: MIT` in [`CITATION.cff`](CITATION.cff) and [`README.md`](README.md):

```text
MIT License

Copyright (c) 2026 Samudra-Bose

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

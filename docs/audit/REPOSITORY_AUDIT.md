# Repository audit and migration summary

Updated: 2026-12-13

## Audit artifacts

- `REPOSITORY_INVENTORY.csv` lists each file from the pre-cleanup source snapshot, all **694** generated runtime-workspace files present during the audit, and new archive/configuration files. It records file type, purpose, status, imports (for Python), recommendation, and risk. Candidate files were inventoried as untrusted text and not executed.
- `PREVIOUS_WORK_ARCHIVE/MIGRATION_MANIFEST.csv` records each archived or relocated historical file, original path, destination, reason, disposition, and SHA-256 comparison.
- `PREVIOUS_WORK_ARCHIVE/06_BACKUPS/original_snapshots/pre_reorganization_20261213/` preserves a verified **511-file** snapshot of the pre-cleanup project and starter kit.

The `.git` database, `.venv`, pytest cache, and generated `runtime_workspaces/` were excluded from the snapshot as machine/runtime state. Runtime workspace file paths are still listed in the inventory. The official starter-kit source files outside `runs/` match the snapshot byte-for-byte. Its pre-existing `runs/local-baseline/` output remains in place. Sixteen files inside that generated run's candidate Git metadata differ from the snapshot; they were not overwritten or restored during this cleanup. The newly generated `local-baseline-2` result was moved to `evaluation/results/harness_runs/`.

## Decisions

- Keep all active source layers and tests. Migrate the parser test to `ai_interviewer.repository.tree_sitter_parser`; remove the flat import wrappers from active source while preserving byte-identical copies in the historical archive.
- Keep the retrieval benchmark under `evaluation/benchmarks/`. Move one-off inspection scripts and prior claim/retrieval experiments to the archive.
- Preserve all backups, patch scripts, and previous wrapper copies. No active test was archived.
- Move the generated harness run out of `vendor/starter-kit/` to `evaluation/results/harness_runs/`; leave the starter kit's pre-existing run untouched.
- Refresh current root and engineering/testing documentation to reflect tested behavior. The original versions remain in the verified snapshot.
- Do not change `RESEARCH.md` or `SOLUTION.md`.

## Not moved

- `src/ai_interviewer/` now contains only `__init__.py`, `__main__.py`, and the five canonical packages. All 22 forwarding modules and `_compat.py` were removed from active source and preserved in the archive.
- `tests/unit/` and `tests/integration/`: active coverage and passing in the current validation run.
- `vendor/starter-kit/`: official protocol schemas, harness, examples, and candidate input; source outside generated `runs/` is verified unchanged.
- `runtime_workspaces/`: generated candidate processing state; runtime-only and gitignored.
- `src/evidence_grounded_ai_interviewer.egg-info/`: generated package metadata; retained rather than manually deleted and now gitignored.
- `models/`, `configs/`, and evaluation result placeholders: reserved/required structure for later local-model and evaluation work.

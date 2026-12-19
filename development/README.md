# Development workflow

Active implementations live in `src/ai_interviewer/`; keep imports canonical through the five layer packages. Put regression tests in `tests/unit/`, integration tests in `tests/integration/`, and protocol/safety cases in `tests/contract/` or `tests/adversarial/` as those suites are added. Use `evaluation/benchmarks/` for repeatable measurements and `evaluation/results/` for generated outputs.

Do not execute candidate-submitted source. Preserve useful but superseded patches, experiments, backups, and documentation in `PREVIOUS_WORK_ARCHIVE/` with original paths documented in its migration manifest. Keep the official `vendor/starter-kit/` harness and schemas unchanged. Do not edit the separately authored `RESEARCH.md` or `SOLUTION.md`.

The current test and harness evidence is in `docs/testing/TEST_REPORT.md`; known implementation limits and the local-model milestone are in `docs/development/IMPLEMENTATION_STATUS.md`.

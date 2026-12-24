# Kaggle Validation Handoff

Kaggle has not been run from this local task. First manually review and make the desired repository version available in Kaggle (for example, update the notebook's repository checkout or upload the reviewed project archive). Do not independently patch application source in notebook cells.

## Ordered validation

1. Start a fresh Kaggle session with one Tesla T4. Record Python, GPU and available RAM.
2. Obtain the reviewed repository state and `cd` to its root. Confirm `evaluation/canary/fixtures/public-oracle.json`, `vendor/starter-kit/`, and `evaluation/simulation/` exist. The current `.gitignore` excludes `vendor/starter-kit/candidates/`, so mount the official starter-kit as a Kaggle Dataset (or provide the approved candidate fixture input separately); a plain repository checkout does not contain those candidate files.
3. Inspect `llama.cpp` directory, `llama-server` executable and existing model files before downloading/building anything.
4. If needed, build the existing llama.cpp checkout with the previously successful driver path:

   ```bash
   cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=ON -DCMAKE_LIBRARY_PATH=/usr/local/nvidia/lib64
   cmake --build llama.cpp/build --config Release -j2
   ```

   Reuse a working existing binary where possible.

5. Verify the existing Qwen3 GGUF before use:

   ```bash
   sha256sum /path/to/Qwen3-4B-Q4_K_M.gguf
   ```

   Expected historical SHA-256: `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. If the file is elsewhere, locate existing assets before downloading.

6. Start the local Qwen3 server with the existing verified binary/model (adjust paths only):

   ```bash
   ./llama.cpp/build/bin/llama-server -m /path/to/Qwen3-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8080 -c 8192
   ```

7. In another notebook cell, test its OpenAI-compatible endpoint directly with one short request and verify nonempty final `message.content`, `finish_reason`, completion usage and latency. Do not use `reasoning_content` as the answer.
8. Test simulated candidate answers for one fixture and one question:

   ```bash
   AI_INTERVIEWER_LOCAL_LLM_URL=http://127.0.0.1:8080/v1/chat/completions \
   AI_INTERVIEWER_LOCAL_MODEL=local \
   python -m evaluation.simulation --candidate vendor/starter-kit/candidates/candidate_01 --mode ai_only --profile strong --max-questions 1 --local-llm --out /kaggle/working/candidate-answer.json
   ```

   Inspect `answer_provider`, fallback reason, claim checks and `timings_ms`. Rejected raw responses are stored in the OS temp diagnostics JSONL, outside the repository.

9. Test interviewer assessment separately, with deterministic candidate-answer generation:

   ```bash
   AI_INTERVIEWER_LOCAL_LLM_URL=http://127.0.0.1:8080/v1/chat/completions \
   AI_INTERVIEWER_LOCAL_MODEL=local \
   python -m evaluation.simulation --candidate vendor/starter-kit/candidates/candidate_01 --mode ai_only --profile strong --max-questions 1 --assessment-provider local_llm --out /kaggle/working/assessment.json
   ```

10. Review exact supplied evidence IDs/paths/lines, claim status, score level/null, fallback, provider and diagnostics. Never accept an assessment level without allowed code/commit/build evidence.
11. Run one AI-only and one Copilot deterministic integration run; inspect report, notes, provider usage and evidence references. Run the LLM assessment option once in each mode only if initial checks work.
12. Check ranking independently with controlled reports, then with six newly generated reports under one shared JD and the intended provider. Do not reuse old fallback-generated reports as proof.
13. Run the official canary on its separate Qwen2.5 model:

   ```bash
   python -m evaluation.canary.run_qwen_canary --out /kaggle/working/qwen-canary-result.json
   ```

   This downloads/loads the exact pinned public model only if Kaggle cache lacks it. Confirm expected T4/framework metadata and exact actual IDs `[16, 13, 220, 16]`.

14. Record wall-clock latency, peak GPU memory (`nvidia-smi` before/after), host memory, model SHA-256, model revision, framework versions, output JSON and test outcomes.
15. Restart with a clean Kaggle session and repeat the short endpoint, one interview, one assessment, report, rank and canary commands. Only then consider a broader simulation.

The Qwen2.5 canary is separate from the application Qwen3 GGUF. Do not replace either with the other. Kaggle validation is complete only after actual GPU execution and a matching token-ID result.

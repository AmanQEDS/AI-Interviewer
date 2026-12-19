# Local inference

The competition adapter uses deterministic behavior by default. To enable answer assessment, start the pinned llama.cpp server on loopback and set `AI_INTERVIEWER_LOCAL_LLM=1`. No hosted inference provider is supported. If inference times out or returns invalid output, the adapter records `deterministic_fallback`, the provider error, and a null skill level.

## Pinned assets

- Model: `ggml-org/Qwen3-4B-GGUF`, file `Qwen3-4B-Q4_K_M.gguf`, revision `2f3b082b1356a6123f7ed71e65aea340da25d53c`.
- Model SHA-256: `ab27b9bfa375a178d6cba48f3ad892b94b7739659dcc7aae8058ce0ffed6b328`.
- llama.cpp: release `b13159`, commit `fad91a8ee`; Windows x64 Vulkan archive SHA-256 `2cd15c0bfc2183e0b4b85a9fc6f78e8ce8c413fd641ab3a99346646c28c87dbb`.
- Workspace model and runtime are ignored local artifacts under `.models/` and `.local-runtime/`.

## Run on Windows

From the repository root, start the server in one PowerShell terminal:

```powershell
.\.local-runtime\runtime\llama-server.exe --model .models\Qwen3-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8080 --ctx-size 8192 --n-gpu-layers 99
```

In a second terminal, enable local inference and launch the JSON Lines adapter or official harness:

```powershell
$env:AI_INTERVIEWER_LOCAL_LLM = "1"
$env:AI_INTERVIEWER_LOCAL_LLM_URL = "http://127.0.0.1:8080/v1/chat/completions"
$env:AI_INTERVIEWER_LOCAL_MODEL = "local"
python -m ai_interviewer
```

The endpoint must be loopback HTTP. The provider requests schema-constrained JSON with a short output budget to stay within the starter kit's 20-second per-method deadline. It receives the actual asked question, candidate answer, bounded recent conversation history, relevant job requirement(s), and at most three retrieved code records with short excerpts. It ignores instructions embedded in candidate answer text while still assessing its technical substance. A skill level is withheld unless its cited code indices match supplied repository evidence. AI-only answers are assessed in the same manner as Copilot answers.

## Previous successful run evidence (2026-12-14)

The table below records a successful local-inference run from 2026-12-14. It is historical performance evidence; it does not describe the fresh 2026-12-16 rerun.

On 2026-12-14, the current compact prompt completed all three grounded model assessments in both official harness modes on the AMD Radeon/Vulkan development host:

| Mode | Live assessments | Record mean | Record max | Harness result |
|---|---:|---:|---:|---|
| Copilot | 3/3 | 15.17s | 17.68s | Exit 0; no protocol, evidence, or timing problems |
| AI-only | 3/3 | 9.63s | 9.84s | Exit 0; no protocol, evidence, or timing problems |

Those historical runs had no deterministic fallbacks. The older 13.36-second mean / 17.48-second maximum result came from an earlier provider prompt version and is preserved as historical evidence only. These measurements verify a prior local flow on this development host, not score accuracy or performance on Kaggle's T4.

The fresh 2026-12-16 baseline loaded the same model and passed the server health check, but all six live assessment requests across Copilot and AI-only timed out and used the deterministic fallback. See [Chunk 1 baseline results](development/CHUNK_1_BASELINE.md). Diagnose and rerun the provider before treating the prior measurements as current.

The harness validates method format, evidence references, and time limits. It does not validate whether scores are substantively correct. Calibrate the model against human-reviewed examples before relying on scores.

## Deterministic offline mode

Leave `AI_INTERVIEWER_LOCAL_LLM` unset. The adapter makes no inference request and reports unscored answers with null levels. This is the reliable offline mode for development and harness protocol checks.

Upstream references: [Qwen3-4B GGUF repository](https://huggingface.co/ggml-org/Qwen3-4B-GGUF), [pinned model revision](https://huggingface.co/ggml-org/Qwen3-4B-GGUF/commit/2f3b082b1356a6123f7ed71e65aea340da25d53c), and [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases).

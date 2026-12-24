# Official Qwen Canary

This is an isolated reproduction check for the supplied public oracle. It uses **Qwen/Qwen2.5-1.5B** at revision `8faed761d45a263340a0528343f099c05c9a4323`, FP16, the exact supplied `prompt_ids`, greedy decoding, and exactly four generated tokens. The expected IDs are `[16, 13, 220, 16]`.

It is distinct from the application model, Qwen3-4B Q4_K_M through llama.cpp. Do not use the application GGUF for this check.

Run from repository root in the Kaggle T4 GPU session after its torch/transformers packages are available:

```bash
python -m evaluation.canary.run_qwen_canary --out /kaggle/working/qwen-canary-result.json
```

The process exits nonzero when inference fails or token IDs differ. Output includes actual/expected IDs, hardware, pinned revision, dtype, framework versions and decoding settings. Local schema tests do not download weights or establish T4 parity:

```bash
python -m pytest evaluation/canary/tests/ -q
```

Expected environment metadata from the oracle is Tesla T4, `torch 2.12.0+cu126`, and `transformers 5.15.1`. Any mismatch is reported; generated token IDs remain the pass/fail criterion.

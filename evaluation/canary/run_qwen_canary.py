"""Run the official Qwen2.5-1.5B token-ID canary in Kaggle's GPU runtime."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "public-oracle.json"


def load_fixture(path: str | Path = FIXTURE) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    required = {"target", "revision", "request", "gpu", "dtype", "torch", "transformers", "expected_token_ids"}
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError("Oracle must contain exactly the official top-level fields")
    request = value["request"]
    if not isinstance(request, dict) or set(request) != {"request_id", "arrival_ms", "prompt_ids", "output_tokens"}:
        raise ValueError("Oracle request fields do not match the official schema")
    if value["target"] != "Qwen/Qwen2.5-1.5B" or value["revision"] != "8faed761d45a263340a0528343f099c05c9a4323":
        raise ValueError("Official model target or pinned revision was changed")
    if request["output_tokens"] != 4 or len(request["prompt_ids"]) != 16:
        raise ValueError("Official token count or prompt token IDs are invalid")
    if value["expected_token_ids"] != [16, 13, 220, 16]:
        raise ValueError("Official expected token IDs were changed")
    if not all(isinstance(token, int) and not isinstance(token, bool)
               for token in request["prompt_ids"] + value["expected_token_ids"]):
        raise ValueError("Token IDs must be integers")
    return value


def run_canary(fixture_path: str | Path = FIXTURE) -> dict:
    fixture = load_fixture(fixture_path)
    try:
        import torch
        import transformers
        from transformers import AutoModelForCausalLM
    except ImportError as exc:
        raise RuntimeError("Canary requires the Kaggle torch and transformers runtime") from exc
    if not torch.cuda.is_available():
        raise RuntimeError("Official canary requires CUDA; run it in the Kaggle GPU runtime")
    device_name = torch.cuda.get_device_name(0)
    model = AutoModelForCausalLM.from_pretrained(
        fixture["target"], revision=fixture["revision"], torch_dtype=torch.float16,
        device_map="cuda:0", trust_remote_code=False,
    )
    input_ids = torch.tensor([fixture["request"]["prompt_ids"]], dtype=torch.long, device="cuda:0")
    with torch.inference_mode():
        output = model.generate(input_ids=input_ids, do_sample=False, num_beams=1,
                                max_new_tokens=4, min_new_tokens=4, use_cache=True)
    actual = output[0, input_ids.shape[1]:].detach().cpu().tolist()
    loaded_revision = getattr(model.config, "_commit_hash", None)
    return {
        "request_id": fixture["request"]["request_id"], "target": fixture["target"],
        "revision": fixture["revision"], "loaded_revision": loaded_revision,
        "revision_match": loaded_revision in {None, fixture["revision"]},
        "expected_token_ids": fixture["expected_token_ids"],
        "actual_token_ids": actual,
        "match": actual == fixture["expected_token_ids"] and loaded_revision in {None, fixture["revision"]},
        "hardware": device_name, "expected_hardware": fixture["gpu"],
        "dtype": str(next(model.parameters()).dtype), "expected_dtype": fixture["dtype"],
        "torch": torch.__version__, "expected_torch": fixture["torch"],
        "transformers": transformers.__version__, "expected_transformers": fixture["transformers"],
        "python": platform.python_version(),
        "decoding": {"do_sample": False, "num_beams": 1, "new_tokens": fixture["request"]["output_tokens"]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=str(FIXTURE))
    parser.add_argument("--out", help="Optional JSON result path")
    args = parser.parse_args()
    result = run_canary(args.fixture)
    rendered = json.dumps(result, indent=2)
    print(rendered)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    return 0 if result["match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

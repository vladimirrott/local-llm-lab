# local-llm-lab

Experiments with open-weight coding models on a laptop with a 6 GB GPU. A llama.cpp router serves the models, and
[pi](https://github.com/earendil-works/pi) (`@earendil-works/pi-coding-agent`, a terminal coding agent) talks to it. Each model runs the same four tasks, and the
harness records tokens per second from the server's own timing log.

Status: the harness and its tests are done. Measured results are added after the first full run.

## Hardware

| Part | Spec |
|---|---|
| CPU | Intel Core i5-13420H, 4 P-cores + 4 E-cores, 12 threads, AVX2 |
| GPU | NVIDIA RTX 3050 Laptop, 6 GB VRAM (about 5.8 GB usable), PCIe 4.0 x8 |
| RAM | 30 GiB, about 20 GB/s read bandwidth (measured) |

A mixture-of-experts model that does not fit in VRAM keeps its expert weights in system RAM, so generation speed is bounded by
RAM bandwidth. Rough ceiling: tokens per second ≈ efficiency × 20 GB/s ÷ gigabytes of weights read per token, with efficiency
around 0.5 to 0.65. The benchmark measures how close the laptop gets.

## Models

| Id | Model | Quant | File size | Notes from the model card (vendor-reported) |
|---|---|---|---|---|
| `mellum` | JetBrains Mellum2.1-12B-A2.5B-Thinking | Q4_K_M | 8.1 GB | 2.5B active parameters, Apache 2.0. LiveCodeBench v6 82.0, HumanEval+ 91.5, SWE-bench Verified 47.0, Terminal-Bench 2.1 17.4 |
| `gptoss` | OpenAI gpt-oss-20b | MXFP4 | 12.1 GB | 21B total, 3.6B active, Apache 2.0 |
| `qwen36` | Qwen3.6-35B-A3B (Unsloth dynamic) | UD-Q3_K_XL | about 17 GB | 35B total, 3B active, 262k context, Apache 2.0. SWE-bench Verified 73.4 |

Benchmark numbers on the cards are the vendors' own and were not reproduced here.

## What runs

| Task | Tools | What it checks | Score |
|---|---|---|---|
| `fix-bug` | on | Two seeded bugs in `stats.py` (`moving_average` off by one, `percentile` rank). The model edits files and runs the tests in a scratch copy | `unittest` passes and `test_stats.py` is byte-identical |
| `review` | off | Review a diff with three seeded defects: SQL injection, an unclosed file, a chunking loop that drops the last chunk | keywords per defect |
| `json-extract` | off | Pull seven fields from an invoice message and answer with JSON only | exact values, JSON-only output |
| `explain` | off | Explain B-tree versus LSM-tree in under 120 words, mentioning write amplification | word count and phrase |

Raw speed comes from `llama bench`: prompt processing (pp512) and generation (tg128) at 4, 6 and 8 threads, with all experts
forced onto the CPU, and with 0 and 4096 tokens already in context. Speed through pi is read from the server log: every
request prints its prompt and generation timings, and the harness sums tokens over time for the whole task.

## Reproduce

Needs [llama.cpp](https://github.com/ggml-org/llama.cpp) (build b12826 with CUDA), pi 1.7.0, Python 3 and curl.

```sh
hf download JetBrains/Mellum2.1-12B-A2.5B-Thinking-GGUF Mellum2.1-12B-A2.5B-Thinking-Q4_K_M.gguf --local-dir ~/models/mellum2.1
hf download ggml-org/gpt-oss-20b-GGUF gpt-oss-20b-MXFP4.gguf --local-dir ~/models/gpt-oss-20b
hf download unsloth/Qwen3.6-35B-A3B-GGUF Qwen3.6-35B-A3B-UD-Q3_K_XL.gguf --local-dir ~/models/qwen3.6-35b-a3b

scripts/run-all.sh                  # bench, then the four tasks per model through pi, then results/SUMMARY.md
scripts/run-pi-task.sh qwen36 review    # one task on one model (router must be up: scripts/serve.sh start)
python3 -m unittest discover -s tests   # tests for the parser, the scorers and the summary
```

Run on a plugged-in, idle machine. A download or a browser in the background changes the numbers.

## Caveats

- One run per task and model. The scores are keyword and exact-value checks, a smoke test and not a quality benchmark.
- Generation speed includes the model's reasoning tokens, because the server counts them. The reasoning budget is 4096 tokens.
- Prompt-processing speed depends on prompt length: short prompts measure lower than long ones.
- Numbers belong to this laptop, its power profile and its thermals. They do not transfer to other CPUs.
- pi runs with an isolated agent directory (`.run/pi-agent`), no user context files, no extensions and no skills.

---

To cite this project: Rotariu, V. (2026). *local-llm-lab* [Computer software]. <https://github.com/vladimirrott/local-llm-lab>

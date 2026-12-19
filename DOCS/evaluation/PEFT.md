# PEFT: LoRA fine-tuning of the question classifier (bonus)

We trained a small LoRA adapter so that a 1.5B model can do the `classify` step: intent, complexity, escalation reason and document hints. Fees and rules are **not** trained into the model; answering them stays with retrieval. The app still uses its usual model. This is an experiment, not a change to the running system.

## Setup

| | |
|---|---|
| Base model | `mlx-community/Qwen2.5-1.5B-Instruct-4bit` (already 4-bit, so this is LoRA on a quantized model) |
| Method | LoRA, rank 8, last 8 layers: 2.6M of 1,544M parameters trained (0.17%) |
| Training | 600 steps, batch 4, Adam 1e-4, seed 7, about 17 minutes on an Apple M5 (24 GB) |
| Data | 683 synthetic questions from templates (`finetune/make_data.py`): 615 train, 68 validation |
| Adapter | `finetune/adapter/adapters.safetensors`, 10 MB |

The training examples use the same system prompt and question wrapper as the app.

## Test

The 55 labeled questions (`data/sample_queries.json`, 33; `data/evaluation/held_out.json`, 22). None is used in training, and the generator drops anything close to one of them. Before and after use the same model, prompt and greedy decoding.

## Results

Recorded in `results/peft/base.json` and `lora.json`, run on 2026-12-19. Each cell is all 55 / held-out 22.

| Check | Before LoRA | After LoRA |
|---|---|---|
| Intent correct | 63.6% / 72.7% | **98.2% / 95.5%** |
| Escalation reason correct (7 / 2 cases) | 0% / 0% | **100% / 100%** |
| Document hints found (38 / 15 cases) | 0% / 0% | **78.9% / 80.0%** |
| Complexity correct | **85.5% / 81.8%** | 81.8% / 72.7% |
| Seconds per question (mean) | 0.39 / 0.37 | 0.52 / 0.51 |

## What this does and does not show

- **LoRA taught the model our labels.** Before training it often put an escalation reason in the intent field and never named a document.
- **Complexity got worse.** Always answering "simple" would score 89% (49 of 55), and both the base and the tuned model are below that. The tuned model calls many single-fee questions `multi_step`. A likely cause is the training templates, where "How much is X per semester and when must it be paid?" is `multi_step` and lists the payment document. We did not fix the templates and retrain, because that diagnosis used held-out errors.
- **It does not beat the app's model.** The last recorded run of `qwen3:8b` on these questions (`results/evaluation/20261215T184658Z_ollama_qwen3-8b/`) had intent 55/55, escalation reason 11/11 and complexity 49/55. That run was on a different machine and counts the reason over more cases, and latencies are not comparable.
- **The data is templated.** Validation loss fell to 0.002, which mostly means the validation questions look like the training ones. The 55 test questions are the only meaningful check.
- **The test set is small and not blind.** The person or tool writing the templates had seen the test questions. One case is 1.8 points (4.5 on held-out).

## Run it

Apple Silicon only.

```bash
pip install -r requirements.txt -r requirements-finetune.txt
python -m finetune.make_data
python -m finetune.eval_classifier --out results/peft/base.json
python -m mlx_lm lora -c finetune/lora.yaml
python -m finetune.eval_classifier --adapter finetune/adapter --out results/peft/lora.json
```

<p align="center">
  <img src="docs/sarika_bird.jpg" alt="Sarika mascot" width="200">
</p>

<h1 align="center">Sarika</h1>
<p align="center"><i>Grounded persona-driven dialogue data for sales persuasion agents</i></p>

<p align="center">
  A research pipeline for building and evaluating a <b>sales agent that stays factual and does not pressure the buyer</b>,
  grounded in Amazon Reviews 2023 (Electronics, Clothing, Home &amp; Kitchen).
</p>

---

## Why this project

Training data for sales agents today has two measurable flaws:

- **~48%** of cited sentences contain at least one mis-cited product claim, even under the strongest published in-context grounding. — *Cite Before You Speak*, Amazon Research, arXiv 2025.
- **LLM buyer simulators resist a sale at about half the rate of real customers**, so agents trained against them overstate conversion. — *Simulated Customers Never Walk Away*, Chen et al., 2026.

Current datasets cannot see either problem. Agents are trained until they *report* strong sales performance while still asserting unverifiable facts to simulated buyers who give in too easily.

**This project releases a public sales-dialogue dataset that closes all three gaps at once:**
buyers come from real purchase sequences, every seller claim is checked at the sentence level against a structured product fact sheet, and the reward signal is not conversion-only.

---

## Research questions

| # | Question | How we test it |
|---|---|---|
| **RQ1** | Are personas grounded in real purchase data more diverse and realistic than personas an LLM invents? | Compare against Nemotron-Personas and PersonaHub through the same scenario generator + human rating |
| **RQ2** | Does training on fact-checked dialogues raise need-fit and lower factual-error rate at matched conversion? | Baselines: zero-shot LLM, CSI-style prompting, PersuGPT-style data |
| **RQ3** | Does a conversion-only reward push the agent toward over-budget sales and false urgency? | Direct ablation: composite reward vs. conversion-only reward, same architecture and data |
| **RQ4** | Do learned strategies transfer to a product category not seen in training? | Leave-one-category-out across Electronics, Clothing, Home &amp; Kitchen |

---

## What the code in this repo does

A nine-module pipeline. Each module reads the output of the ones before it.

| Module | Role | Status |
|---|---|---|
| **M1** | Data ingestion &amp; filtering — reads Amazon reviews → verified-purchase → k-core → user-level train/val/test split | ✓ shipped |
| **M2** | Fact sheet builder — one fact sheet per ASIN from metadata + ABO; every field has a stable `field_id` | ✓ shipped |
| **M3** | Persona builder — three labelled layers: observed, inferred-with-evidence, assigned (from OPeRA &amp; Twin-2K-500 distributions) | in progress |
| **M4** | Scenario planner — target item + candidate shelf + planned outcome | — |
| **M5** | Dialogue generator — batch generation from scenario specs | — |
| **M6** | Quality checker — every atomic claim labelled Supports / Refutes / NEI against the fact sheet; any Refutes rejects the dialogue | — |
| **M7** | Buyer simulator — gated by three validation checks (fidelity / resistance / human agreement) before any downstream use | — |
| **M8** | Agent training — SFT then simulation-based preference optimisation, composite reward vs. conversion-only (RQ3) | — |
| **M9** | Evaluation harness — intrinsic + extrinsic + human study + should-not-sell test set | — |

**Pipeline-wide rules that every module must follow:**

- Everything runs **inside Docker** — base image and dependencies pinned for reproducibility.
- Every LLM call goes through `CachedLLMClient` — calls are deterministic and replayable.
- Every output carries metadata: git commit hash, seed, config, timestamp.
- Train / val / test is split **by user**; test users never appear in M3–M6 or M8.
- M5 (generator), M6 (judge) and M7 (simulator) must come from **different model families**.
- Every change ships through a Pull Request — no direct commits to `main`.

**Current numbers from the shipped pipeline:** 14,980 users · 245,570 purchases · 157,253 fact sheets (99.86% coverage).

---

## Documentation

- [`architecture.md`](architecture.md) — DAG, data layout, source layout, run configuration
- [`requirement/Mx/requirement.md`](requirement/) — specification for each module (source of truth)
- [`reports/`](reports/) — post-shipping reports for completed modules
- [`CHANGELOG.md`](CHANGELOG.md) — major pipeline changes

## Running

```bash
docker build -t sarika .
docker run --rm -v $(pwd)/data:/data sarika python -m src.orchestrator run --module M1
```

---

## Author

**Chanut Sunatho** — Applied Computer Science
Advisor: **Asst. Prof. Dr. Peerasak Intarapaiboon**

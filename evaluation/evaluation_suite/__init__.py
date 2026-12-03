"""Evaluation Suite Package (Stages 5–6).

Dedicated backend module for the Evaluation (Measurement & Release Gates) tab:
- Dataset & Benchmark Explorer (human-reviewed NLU, RAG, E2E sets)
- Tier 1: NLU, RAG Ablation, Confidence Calibration (0.60), Latency/Cost
- Tier 2: End-to-End 3-Layer Draft Test Oracle & Wilson 95% CI
- Tier 3: Human-AI Collaboration (NED, Rubber-Stamping, UAT/Honeypot)
- Tier 4: Live Drift (PSI), Shadow Mode, System Card & 4-Layer Release Gates
"""

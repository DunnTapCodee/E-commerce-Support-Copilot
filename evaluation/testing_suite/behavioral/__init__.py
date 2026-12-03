"""Consolidated Group 2 Behavioral & Multi-turn Harness package (T-2.1..T-2.3)."""
from evaluation.testing_suite.behavioral.t2_1_basic_and_entities import run_t2_1_basic_and_entities
from evaluation.testing_suite.behavioral.t2_2_perturbations_and_reversals import (
    run_t2_2_perturbations_and_reversals,
)
from evaluation.testing_suite.behavioral.t2_3_multiturn_memory import run_t2_3_multiturn_memory

__all__ = [
    "run_t2_1_basic_and_entities",
    "run_t2_2_perturbations_and_reversals",
    "run_t2_3_multiturn_memory",
]

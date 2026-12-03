"""Modular Group 1 Testing Foundations package (T-01..T-09)."""

from evaluation.testing_suite.foundations.t01_static_analysis import run_t01_static_analysis
from evaluation.testing_suite.foundations.t02_type_checking import run_t02_type_checking
from evaluation.testing_suite.foundations.t03_data_schema import run_t03_data_schema
from evaluation.testing_suite.foundations.t04_temporal_timezone import run_t04_temporal_timezone
from evaluation.testing_suite.foundations.t05_data_leakage import run_t05_data_leakage
from evaluation.testing_suite.foundations.t06_backend_unit import run_t06_backend_unit
from evaluation.testing_suite.foundations.t07_frontend_unit import run_t07_frontend_unit
from evaluation.testing_suite.foundations.t08_artifact_loading import run_t08_artifact_loading
from evaluation.testing_suite.foundations.t09_pipeline_smoke import run_t09_pipeline_smoke

__all__ = [
    "run_t01_static_analysis",
    "run_t02_type_checking",
    "run_t03_data_schema",
    "run_t04_temporal_timezone",
    "run_t05_data_leakage",
    "run_t06_backend_unit",
    "run_t07_frontend_unit",
    "run_t08_artifact_loading",
    "run_t09_pipeline_smoke",
]

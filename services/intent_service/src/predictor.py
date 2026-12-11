"""Explicit artifact registry; no directory scanning or automatic training."""
import importlib.metadata
import json
import os
import re
import time
import warnings
from pathlib import Path

import logging
import numpy as np
from contracts.llm_failover import get_default_openai_model, is_external_llm_disabled
from contracts.runtime_faults import is_fault_active
from contracts.schemas import IntentPredictionResponse
from services.intent_service.src.llm_classifier import LLMIntentClassifier
from services.intent_service.src.pipeline.dataset import TARGET_INTENTS, OOS_LABEL
from services.intent_service.src.preprocessing import preprocess, segment_vi
from services.intent_service.src.normalizer import normalize_vietnamese_query
from services.intent_service.src.router import LanguageRouter

ROOT = Path(__file__).resolve().parents[3]
logger = logging.getLogger(__name__)


def softmax(logits):
    values = np.asarray(logits, dtype=np.float64)
    values -= values.max(axis=-1, keepdims=True)
    exp = np.exp(values)
    return exp / exp.sum(axis=-1, keepdims=True)


class SklearnBackend:
    """Load a local-version sklearn pipeline with calibrated predict_proba."""
    def __init__(self, path, meta):
        import joblib
        actual = importlib.metadata.version('scikit-learn')
        expected = meta['library_versions']['scikit-learn']
        if actual != expected:
            raise RuntimeError(f'scikit-learn mismatch: artifact={expected}, runtime={actual}. Retrain locally.')
        self.model = joblib.load(path / meta.get('model_file', 'model.joblib'))
        if not hasattr(self.model, 'predict_proba'):
            raise ValueError('Serving requires calibrated predict_proba')
        if list(map(str, self.model.classes_)) != meta['classes']:
            raise ValueError('Artifact class order differs from meta.json')

    def predict_proba(self, text):
        return self.model.predict_proba([text])[0]


class OnnxTransformerBackend:
    """CPU ONNX transformer with optional PhoBERT word segmentation."""
    def __init__(self, path, meta):
        import onnxruntime as ort
        from transformers import AutoTokenizer
        self.meta = meta
        self.tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True)
        options = ort.SessionOptions()
        if os.getenv('INTENT_NUM_THREADS'):
            options.intra_op_num_threads = int(os.environ['INTENT_NUM_THREADS'])
            options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path / meta.get('model_file', 'model_int8.onnx')), sess_options=options, providers=['CPUExecutionProvider'])
        self.input_names = {i.name for i in self.session.get_inputs()}

    def encode(self, text):
        if self.meta.get('needs_word_segmentation'):
            text = segment_vi(text)
        encoded = self.tokenizer(text, return_tensors='np', truncation=True, max_length=self.meta.get('max_length', 64))
        return {name: np.asarray(encoded[name], dtype=np.int64) for name in self.input_names}

    def predict_proba(self, text):
        logits = self.session.run(None, self.encode(text))[0][0]
        return softmax(logits / float(self.meta.get('temperature', 1.0)))


class MiniLMLRBackend(OnnxTransformerBackend):
    """ONNX MiniLM mean pooling + normalization + locally fitted LR."""
    def __init__(self, path, meta):
        super().__init__(path, meta)
        import joblib
        expected = meta['library_versions']['scikit-learn']
        if expected != importlib.metadata.version('scikit-learn'):
            raise RuntimeError('MiniLM LR must be retrained with the serving sklearn version')
        self.lr = joblib.load(path / 'lr.joblib')
        if list(map(str, self.lr.classes_)) != meta['classes']:
            raise ValueError('LR class order differs from metadata')

    def predict_proba(self, text):
        inputs = self.encode(text)
        hidden = self.session.run(None, inputs)[0]
        mask = inputs['attention_mask'][..., None]
        pooled = (hidden * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1, None)
        pooled /= np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
        return self.lr.predict_proba(pooled)[0]


class NumpyLinearBackend:
    """Serialization-safe TF-IDF + calibrated linear classifier using pure NumPy + JSON.

    Eliminates scikit-learn pickle version coupling (e.g. 1.6.1 vs 1.9.1) across local,
    CI, and Docker environments while preserving deterministic calibrated probabilities.
    """

    TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")

    def __init__(self, path: Path, meta: dict):
        self.meta = meta
        self.classes = [str(c) for c in meta["classes"]]
        vocab_payload = json.loads((path / meta.get("vocab_file", "vocab.json")).read_text(encoding="utf-8"))
        self.vocab: dict[str, int] = {str(k): int(v) for k, v in vocab_payload["vocab"].items()}
        self.ngram_max = int(meta.get("ngram_max", 2))
        self.sublinear_tf = bool(meta.get("sublinear_tf", True))
        self.temperature = float(meta.get("temperature", 1.0))

        weights = np.load(path / meta.get("weights_file", "weights.npz"), allow_pickle=False)
        self.idf = np.asarray(weights["idf"], dtype=np.float64)
        self.coef = np.asarray(weights["coef"], dtype=np.float64)
        self.intercept = np.asarray(weights["intercept"], dtype=np.float64)

        if self.coef.shape != (len(self.classes), len(self.idf)):
            raise ValueError("NumpyLinearBackend coef shape does not match classes/vocabulary")
        if self.intercept.shape != (len(self.classes),):
            raise ValueError("NumpyLinearBackend intercept shape does not match classes")

    def _vectorize(self, text: str) -> tuple[np.ndarray, int]:
        tokens = self.TOKEN_RE.findall(text.lower())
        counts: dict[int, int] = {}
        n_tokens = len(tokens)
        for n in range(1, self.ngram_max + 1):
            if n_tokens < n:
                continue
            for i in range(n_tokens - n + 1):
                feat = tokens[i] if n == 1 else " ".join(tokens[i : i + n])
                idx = self.vocab.get(feat)
                if idx is not None:
                    counts[idx] = counts.get(idx, 0) + 1

        vec = np.zeros(len(self.idf), dtype=np.float64)
        if not counts:
            return vec, 0

        for idx, tf in counts.items():
            tf_val = (1.0 + np.log(tf)) if self.sublinear_tf else float(tf)
            vec[idx] = tf_val * self.idf[idx]

        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec, len(counts)

    def predict_proba(self, text: str) -> np.ndarray:
        vec, nnz = self._vectorize(text)
        if nnz == 0:
            # Fail-safe OOV distribution: cap confidence well below 0.60 so downstream escalates
            probs = np.full(len(self.classes), 0.85 / max(1, len(self.classes) - 1), dtype=np.float64)
            if OOS_LABEL in self.classes:
                probs[self.classes.index(OOS_LABEL)] = 0.15
            return probs / probs.sum()

        logits = (self.coef @ vec + self.intercept) / max(self.temperature, 1e-6)
        return softmax(logits)


BACKENDS = {
    'sklearn': SklearnBackend,
    'numpy_linear': NumpyLinearBackend,
    'onnx_transformer': OnnxTransformerBackend,
    'minilm_lr': MiniLMLRBackend,
}


class IntentPredictor:
    """Bilingual runtime inference engine supporting Module 1 router and legacy baselines."""

    def __init__(self, model_source=None, routing_mode=None, intent_backend=None):
        raw_source = model_source or os.getenv('INTENT_MODEL_DIR', str(ROOT / 'artifacts/models/intent'))
        self.model_dir = Path(raw_source)
        self.routing_mode = routing_mode or os.getenv('INTENT_ROUTING_MODE', 'router')
        if self.routing_mode not in {'router', 'multilingual'}:
            raise ValueError('INTENT_ROUTING_MODE must be router or multilingual')

        self._explicit_backend = intent_backend is not None
        self.intent_backend = (intent_backend or os.getenv("INTENT_BACKEND", "llm")).lower()
        if self.intent_backend not in {"llm", "hybrid", "ml"}:
            raise ValueError(
                f"Unsupported INTENT_BACKEND '{self.intent_backend}'. Expected one of: llm, hybrid, ml."
            )
        self.llm_classifier = LLMIntentClassifier()

        self.backends = {}
        self.metadata = {}
        self.fallback_backends = {}
        self.fallback_metadata = {}
        self.legacy_model = None
        self.is_legacy = False

        router, self.backends, self.metadata = self._load_routed_dir(self.model_dir)
        self.router = router or LanguageRouter()

        if model_source is None:
            fallback_dir = Path(os.getenv('INTENT_FALLBACK_MODEL_DIR', str(ROOT / 'artifacts/models/intent')))
            if fallback_dir.exists() and fallback_dir.resolve() != self.model_dir.resolve():
                _, self.fallback_backends, self.fallback_metadata = self._load_routed_dir(fallback_dir)
            if not self.fallback_backends:
                self._load_legacy_model(None)
        elif not self.backends:
            self._load_legacy_model(raw_source)

    def _load_routed_dir(self, base_dir: Path):
        """Load LanguageRouter and calibrated backends from a routed model directory."""
        router_dir = base_dir / 'router'
        if not (router_dir.exists() and (router_dir / 'meta.json').exists()):
            return None, {}, {}
        router = LanguageRouter.load(router_dir)
        backends, metadata = {}, {}
        for lang in (('multi',) if self.routing_mode == 'multilingual' else ('vi', 'en')):
            path = base_dir / lang
            if (path / 'meta.json').exists():
                meta = json.loads((path / 'meta.json').read_text(encoding='utf-8'))
                if meta.get('backend') in BACKENDS:
                    try:
                        backends[lang] = BACKENDS[meta['backend']](path, meta)
                        metadata[lang] = meta
                    except Exception as exc:
                        logger.warning("[IntentPredictor] Failed to load %s backend at %s: %s", lang, path, exc)
        return router, backends, metadata

    def _load_legacy_model(self, model_source):
        """Fallback to local model (3-component or single-pipeline) if Module 1 artifacts are not yet deployed."""
        import joblib
        multi_dirs = [
            ROOT / "ML-model",
            ROOT / "artifacts" / "models" / "legacy_linearsvc_en",
            ROOT / "ML-modeel",
        ]
        if model_source:
            p = Path(model_source)
            if p.is_dir():
                multi_dirs.insert(0, p)

        for d in multi_dirs:
            if d.exists() and (d / "model_intent_full.pkl").exists() and (d / "tfidf_vectorizer_full.pkl").exists() and (d / "label_encoder_full.pkl").exists():
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", category=UserWarning)
                        self.legacy_model = joblib.load(d / "model_intent_full.pkl")
                        self.legacy_vectorizer = joblib.load(d / "tfidf_vectorizer_full.pkl")
                        self.legacy_encoder = joblib.load(d / "label_encoder_full.pkl")
                    self.legacy_classes = [str(c) for c in self.legacy_encoder.classes_]
                    self.is_multi_component = True
                    self.is_legacy = True
                    return
                except Exception:
                    pass

        # Single pipeline fallback
        single_files = [
            ROOT / "artifacts" / "models" / "intent_model.pkl",
        ]
        if model_source and Path(model_source).is_file():
            single_files.insert(0, Path(model_source))

        for f in single_files:
            if f.exists():
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", category=UserWarning)
                        self.legacy_model = joblib.load(f)
                    self.legacy_classes = [str(c) for c in getattr(self.legacy_model, "classes_", [])]
                    self.is_multi_component = False
                    self.is_legacy = True
                    return
                except Exception:
                    pass

    @property
    def has_ml_artifacts(self) -> bool:
        """Return True when at least one local ML artifact backend is loaded."""
        if is_fault_active("intent_ml_unavailable"):
            return False
        return bool(self.backends) or bool(self.fallback_backends) or (self.legacy_model is not None)

    @property
    def models(self):
        openai_model = get_default_openai_model()
        ml_models = (
            {lang: meta["method"] for lang, meta in self.metadata.items()}
            if self.metadata
            else (
                {lang: meta["method"] for lang, meta in self.fallback_metadata.items()}
                if self.fallback_metadata
                else ({"legacy": "baseline_sklearn"} if self.legacy_model is not None else {})
            )
        )
        if self.intent_backend == "llm":
            info: dict = {"primary": f"openai_compatible:{openai_model}"}
            if ml_models:
                info["ml_fallback"] = ml_models
            return info
        if self.intent_backend == "hybrid":
            return {
                "primary": f"openai_compatible:{openai_model}",
                "ml_fallback": ml_models if ml_models else "unavailable",
            }
        return ml_models

    @property
    def is_loaded(self):
        return (self.intent_backend in {"llm", "hybrid"}) or self.has_ml_artifacts

    @staticmethod
    def _infer_routed_backend(backend, meta: dict, text: str, language: str, start: float) -> IntentPredictionResponse:
        """Execute a single routed ML backend and build a calibrated IntentPredictionResponse."""
        probs = np.asarray(backend.predict_proba(text), dtype=float)
        if probs.shape != (len(meta['classes']),) or not np.isfinite(probs).all() or (probs < 0).any():
            raise ValueError('Backend returned invalid probabilities')
        best = int(probs.argmax())
        intent = meta['classes'][best]
        conf = float(probs[best])
        top_probs = {meta['classes'][i]: round(float(probs[i]), 4) for i in np.argsort(probs)[::-1][:5]}
        return IntentPredictionResponse(
            intent=intent,
            confidence=conf,
            is_in_scope=intent in TARGET_INTENTS and intent != OOS_LABEL,
            all_probabilities=top_probs,
            language=language,
            model_name=meta.get('method', 'module1_model'),
            confidence_source="calibrated_ml",
            latency_ms=(time.perf_counter() - start) * 1000,
        )

    def _predict_ml(self, query: str) -> IntentPredictionResponse:
        """Execute primary routed ML backend (ONNX), falling back to TF-IDF/LinearSVC on failure."""
        start = time.perf_counter()
        raw_text = query.strip()
        norm_text, was_norm = normalize_vietnamese_query(raw_text)
        text = preprocess(norm_text) if callable(globals().get("preprocess")) else norm_text
        language = self.router.detect(raw_text)
        key = 'multi' if self.routing_mode == 'multilingual' else language

        # 1. Primary routed backend (e.g. xlmr_vi_direct / roberta ONNX)
        if key in self.backends and key in self.metadata:
            try:
                return self._infer_routed_backend(self.backends[key], self.metadata[key], text, language, start)
            except Exception as exc:
                logger.warning("[IntentPredictor] Primary ML backend '%s' failed (%s); falling back to TF-IDF.", key, exc)

        # 1b. Secondary routed fallback (numpy_linear TF-IDF)
        if key in self.fallback_backends and key in self.fallback_metadata:
            try:
                return self._infer_routed_backend(
                    self.fallback_backends[key], self.fallback_metadata[key], text, language, start
                )
            except Exception as exc:
                logger.warning("[IntentPredictor] Secondary TF-IDF backend '%s' failed (%s).", key, exc)

        # 2. Legacy baseline inference
        if self.legacy_model is not None:
            if getattr(self, "is_multi_component", False):
                X = self.legacy_vectorizer.transform([text])
                is_oov = (X.nnz == 0)
                if hasattr(self.legacy_model, "decision_function"):
                    scores = self.legacy_model.decision_function(X)[0]
                    best = int(np.argmax(scores))
                    top_score = float(scores[best])
                    
                    sorted_scores = np.sort(scores)[::-1]
                    runner_up = float(sorted_scores[1]) if len(sorted_scores) > 1 else -1.0
                    margin_gap = max(0.0, top_score - runner_up)

                    if is_oov or top_score <= 0:
                        conf = 0.10 if is_oov else float(1.0 / (1.0 + np.exp(-1.5 * top_score)))
                        conf = min(conf, 0.45)
                    else:
                        effective_score = top_score + 0.35 * margin_gap
                        conf = float(1.0 / (1.0 + np.exp(-2.0 * effective_score)))

                    probs = softmax(scores)
                    top_probs = {self.legacy_classes[i]: round(float(probs[i]), 4) for i in np.argsort(probs)[::-1][:5]}
                else:
                    best = int(self.legacy_model.predict(X)[0])
                    conf = 0.10 if is_oov else 0.85
                    top_probs = {}
                intent = self.legacy_classes[best]
            elif hasattr(self.legacy_model, "predict_proba"):
                probs = self.legacy_model.predict_proba([text])[0]
                classes = self.legacy_classes
                best = int(np.argmax(probs))
                intent = classes[best]
                conf = float(probs[best])
                top_probs = {classes[i]: round(float(probs[i]), 4) for i in np.argsort(probs)[::-1][:5]}
            else:
                intent = str(self.legacy_model.predict([text])[0])
                conf = 0.85
                top_probs = {intent: 1.0}

            return IntentPredictionResponse(
                intent=intent,
                confidence=round(conf, 4),
                is_in_scope=intent in TARGET_INTENTS and intent != OOS_LABEL,
                all_probabilities=top_probs,
                language=language,
                model_name="legacy_baseline",
                confidence_source="calibrated_ml",
                latency_ms=(time.perf_counter() - start) * 1000,
            )

        if self.intent_backend == "ml":
            raise RuntimeError(
                "ML intent artifacts unavailable; external LLM fallback is disabled in 'ml' mode."
            )
        logger.warning(
            "[IntentPredictor] ML artifacts unavailable; using offline semantic fallback instead of live LLM."
        )
        return self.llm_classifier._semantic_fallback(query)

    def predict(self, query: str, dialogue_context: str | None = None) -> IntentPredictionResponse:
        active_backend = self.intent_backend
        if not getattr(self, "_explicit_backend", False):
            from contracts.release_config import get_effective_runtime_config
            cand = str(get_effective_runtime_config().get("intent_backend") or self.intent_backend).strip().lower()
            if cand in {"llm", "hybrid", "ml"}:
                active_backend = cand

        # 1. Pure ML mode (chỉ dùng ML offline, không gọi LLM)
        if active_backend == "ml":
            return self._predict_ml(query)

        # 2. Explicit offline isolation mode: avoid any external LLM calls
        if is_external_llm_disabled():
            if active_backend == "hybrid" and self.has_ml_artifacts:
                return self._predict_ml(query)
            return self.llm_classifier._semantic_fallback(query)

        # 3. LLM Primary -> ML Fallback when LLM is unavailable
        start = time.perf_counter()
        llm_resp: IntentPredictionResponse | None = None
        try:
            llm_resp = (
                self.llm_classifier.predict(query, dialogue_context=dialogue_context)
                if dialogue_context
                else self.llm_classifier.predict(query)
            )
        except Exception as exc:
            logger.warning("[IntentPredictor] Primary LLM call failed (%s).", exc)

        if llm_resp is not None and llm_resp.model_name != "semantic_rule_fallback":
            return llm_resp

        if self.has_ml_artifacts:
            logger.warning("[IntentPredictor] Primary LLM unavailable; falling back to loaded ML model.")
            return self._predict_ml(query)

        logger.error(
            "[IntentPredictor] Both primary LLM and local ML artifacts are unavailable; "
            "returning fail-closed abstention for guardrail escalation."
        )
        return IntentPredictionResponse(
            intent="unknown_query",
            confidence=0.0,
            is_in_scope=False,
            language="vi",
            model_name="unavailable_fallback",
            all_probabilities={},
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
        )

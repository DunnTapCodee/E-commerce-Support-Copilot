FROM python:3.11-slim

RUN useradd -m -u 1000 user

WORKDIR /app

COPY deploy/hf_spaces/requirements.hf.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --default-timeout=100 --retries=5 -r /app/requirements.txt

COPY --chown=user:user deploy/hf_spaces/start_hf.py /app/start_hf.py
COPY --chown=user:user contracts/ /app/contracts/
COPY --chown=user:user services/ /app/services/
COPY --chown=user:user evaluation/ /app/evaluation/
COPY --chown=user:user scripts/ /app/scripts/
COPY --chown=user:user artifacts/ /app/artifacts/
COPY --chown=user:user ML-model/ /app/ML-model/
COPY --chown=user:user benchmark/ /app/benchmark/
COPY --chown=user:user data/ /app/data/

RUN mkdir -p /tmp/copilot_storage /app/reports && \
    chown -R user:user /tmp/copilot_storage /app/reports /app/data /app/artifacts

USER user

ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONPATH=/app \
    PORT=7860

EXPOSE 7860

CMD ["python", "/app/start_hf.py"]

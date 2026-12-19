FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

COPY ml ./ml
COPY api ./api
RUN pip install ./ml ./api

COPY models ./models
COPY demo ./demo

RUN useradd --create-home --uid 10001 app && chown -R app /srv
USER app

ENV MODEL_PATH=/srv/models/baseline \
    DEMO_DIR=/srv/demo \
    PYTHONPATH=/srv/api

EXPOSE 8000
CMD ["sh", "api/start.sh"]

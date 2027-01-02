FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_ROOT_USER_ACTION=ignore

# Packages change rarely, so they get their own layer and are not rebuilt each time.
COPY requirements.lock .
RUN python -m pip install --require-hashes --only-binary :all: -r requirements.lock

COPY pyproject.toml README.md ./
COPY .streamlit .streamlit
COPY src src
RUN python -m pip install --no-deps -e .

# Run as an ordinary user, who may write only to these two folders.
RUN useradd --no-create-home --home-dir /app app \
    && mkdir -p data models && chown app data models
USER app

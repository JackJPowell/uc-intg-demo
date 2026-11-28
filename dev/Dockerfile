# Development Dockerfile with nodemon for auto-reload
FROM python:3.14-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /usr/local/bin/

# Keep the environment outside /app so the source bind mount does not hide it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# Install nodemon for auto-reload on file changes
RUN apt-get update && apt-get install -y npm && npm install -g nodemon

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project

COPY . .

# TODO: Update the path if you rename the intg-demo folder
CMD ["python3", "-u", "intg-demo/driver.py"]

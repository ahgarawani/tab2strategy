# Image for the warehouse provisioning job and the in-container migration service.
# Source code is mounted read-only by docker-compose.yml, so only dependencies are baked in.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md /tmp/build/
COPY stc_migration /tmp/build/stc_migration
RUN pip install --no-cache-dir /tmp/build && pip uninstall -y stc-tableau-strategy-migration && rm -rf /tmp/build
CMD ["python", "-m", "stc_migration.interfaces.platform_cli", "run-local"]

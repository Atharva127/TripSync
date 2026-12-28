# Stage 1: install the packages. Nothing here ends up in the final image unless copied.
FROM python:3.13-slim AS build
RUN python -m venv /venv
# Only this file first, so changing app code does not reinstall every package
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

# Stage 2: what actually runs
FROM python:3.13-slim
# Print logs at once instead of buffering them
ENV PYTHONUNBUFFERED=1 PATH="/venv/bin:$PATH"
RUN useradd --system --no-create-home tripsync
WORKDIR /app
COPY --from=build /venv /venv
COPY alembic.ini .
COPY alembic alembic
COPY app app
COPY frontend frontend
# The files above belong to root, so the app cannot change its own code
USER tripsync
EXPOSE 8000
# List form, so Uvicorn itself receives the stop signal and can finish open requests.
# 0.0.0.0, because 127.0.0.1 would only be reachable from inside the container.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

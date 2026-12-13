FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml .
COPY arcae/ arcae/
COPY testbed/ testbed/
RUN pip install --no-cache-dir -e .

EXPOSE 8080
CMD ["uvicorn", "arcae.api.main:app", "--host", "0.0.0.0", "--port", "8080"]

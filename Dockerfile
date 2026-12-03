# One image: builds the React frontend, then serves it and the API from FastAPI.
#   docker build -t mise .
#   docker run -p 8000:8000 mise      -> http://localhost:8000

FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# LightGBM needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml backend/
COPY backend/mise backend/mise
RUN pip install --no-cache-dir -e ./backend
COPY data data
COPY --from=frontend /app/frontend/dist frontend/dist
WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "mise.api:app", "--host", "0.0.0.0", "--port", "8000"]

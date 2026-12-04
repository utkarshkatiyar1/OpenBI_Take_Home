FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Build the warehouse at image build time (data is synthetic and in the repo)
RUN python -m pipeline.run
ENV PORT=8000
# JWT_SECRET (>=32 chars) and DEMO_PASSWORD must be supplied by the host as secrets
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT}"]

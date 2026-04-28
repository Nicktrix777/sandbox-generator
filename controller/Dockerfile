# AI Controller API Image

FROM python:3.11-slim

# Immutable app code location
WORKDIR /app

ENV PYTHONPATH=/app

# Install dependencies
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy controller code
COPY . /app

# Expose API port
EXPOSE 8000

# Start FastAPI server
CMD ["uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "8000"]
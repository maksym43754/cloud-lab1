FROM python:3.11.11-slim

ENV PYTHONUNBUFFERED=1
RUN useradd -m appuser
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser emulator.py .
USER appuser

CMD ["python", "emulator.py"]

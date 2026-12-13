FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py db.py canonical.py parsing.py stats.py verify.py api.py worker.py events.py messages.py ./
RUN useradd -r app && chown -R app /app
USER app
CMD ["python", "bot.py"]

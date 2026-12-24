FROM python:3.14-slim
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r app
COPY . /app
USER app
HEALTHCHECK NONE
CMD ["python", "/app/app.py"]

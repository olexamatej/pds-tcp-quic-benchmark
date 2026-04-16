FROM python:3.11-slim

WORKDIR /app
RUN pip install --no-cache-dir flask pandas

CMD ["flask", "run", "--host=0.0.0.0", "--port=5000"]

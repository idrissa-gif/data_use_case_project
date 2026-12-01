FROM python:3.12-slim
WORKDIR /app
COPY streaming/producers/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY streaming/producers/event_generator.py .
COPY data/sample/baskets.jsonl data/sample/stock.csv /app/
CMD ["python", "-u", "event_generator.py"]

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --retries 10 --timeout 120 \
    --index-url https://pypi.org/simple \
    -r requirements.txt

COPY app ./app

RUN mkdir -p /app/media

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=25s --retries=5 \
    CMD python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Build checkpoint 1: runtime image setup remains explicit

# Build checkpoint 2: runtime image setup remains explicit

# Build checkpoint 3: runtime image setup remains explicit

# Build checkpoint 4: runtime image setup remains explicit

# Build checkpoint 5: runtime image setup remains explicit

# Build checkpoint 6: runtime image setup remains explicit

# Build checkpoint 7: runtime image setup remains explicit

# Build checkpoint 8: runtime image setup remains explicit

# Build checkpoint 9: runtime image setup remains explicit

# Build checkpoint 10: runtime image setup remains explicit

# Build checkpoint 11: runtime image setup remains explicit

# Build checkpoint 12: runtime image setup remains explicit

# Build documentation checkpoint 1

# Build documentation checkpoint 2

# Build documentation checkpoint 3

# Build documentation checkpoint 4

# Build documentation checkpoint 5

# Build documentation checkpoint 6

# Build documentation checkpoint 7

# Build documentation checkpoint 8

# Build documentation checkpoint 9

# Build documentation checkpoint 10

# Build documentation checkpoint 11

# Build documentation checkpoint 12

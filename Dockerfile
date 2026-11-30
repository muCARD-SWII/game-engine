FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# El archivo del repo se llama "requirements.txt" (con esa ortografia)
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY src ./src

RUN useradd --system --uid 10001 app
USER app

EXPOSE 8000

# Se ejecuta como paquete desde la raiz (el codigo usa imports relativos)
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/root/.cache/huggingface \
    OLLAMA_HOST=http://host.docker.internal:11434
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
# Le fichier historique requirements.txt est au format Windows UTF-16.
# Installer uniquement sa version normalisee UTF-8 (sans doublon torch).
COPY requirements.docker.txt requirements.extra.txt /app/
RUN python -m pip install --upgrade pip && \
    python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.15.0" "torchvision==0.29.2" && \
    python -m pip install -r requirements.docker.txt -r requirements.extra.txt
COPY . /app
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]

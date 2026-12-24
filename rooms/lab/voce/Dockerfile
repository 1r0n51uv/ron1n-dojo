# Voce dei bot (ROOM-020): Pocket TTS di Kyutai su CPU, con l'API audio in stile
# OpenAI e la pagina delle voci. I pesi non stanno nell'immagine: si scaricano
# al primo avvio nel volume, con le condizioni accettate su Hugging Face.
FROM python:3.12-slim-bookworm
RUN apt-get update \
  && apt-get install -y --no-install-recommends ffmpeg \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --uid 1000 --create-home voce \
  && mkdir -p /dati /modelli && chown voce:voce /dati /modelli
# tokenizers 1.0 ha tolto un metodo che pocket-tts 4.0.1 usa.
RUN pip install --no-cache-dir \
  --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
  "pocket-tts==4.0.1" "tokenizers==0.22.2" "torch==2.16.0" "httpx<1"
WORKDIR /app
COPY server.py pagina.html ./
ENV HF_HOME=/modelli VOCE_DATI=/dati PYTHONUNBUFFERED=1
USER voce
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

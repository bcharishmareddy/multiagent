# Backend Dockerfile (ready for Hugging Face Spaces Free CPU 16GB RAM, Railway, or Render)
FROM python:3.12-slim

WORKDIR /app

# Create writable runtime directories (HF Spaces runs as uid 1000 by default)
RUN useradd -m -u 1000 user && \
    mkdir -p /app/data/uploads /app/data/papers /app/data/chroma /home/user/.cache && \
    chown -R user:user /app /home/user

COPY --chown=user:user requirements.txt /app/requirements.txt

# Install CPU-only PyTorch first to avoid CUDA wheels and handle Windows +cpu pin cleanly
RUN grep -v '^torch==' /app/requirements.txt > /tmp/req.txt && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r /tmp/req.txt && \
    rm -f /tmp/req.txt

COPY --chown=user:user app /app/app

USER user
ENV HOME=/home/user \
    PATH="/home/user/.local/bin:$PATH" \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1 \
    PORT=7860

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]

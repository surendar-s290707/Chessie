FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    STOCKFISH_PATH=/usr/games/stockfish STOCKFISH_HASH_MB=16 \
    CHESSIE_DB_PATH=/var/data/chessie.sqlite3
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends stockfish ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Fail the image build if the packaged Linux engine cannot speak UCI and analyse.
RUN test -x "$STOCKFISH_PATH" && python -c "import os,chess,chess.engine; e=chess.engine.SimpleEngine.popen_uci(os.environ['STOCKFISH_PATH'],timeout=5); print(e.id); print(e.analyse(chess.Board(),chess.engine.Limit(depth=1))['score']); e.quit()"

RUN groupadd --gid 10001 chessie && useradd --uid 10001 --gid chessie --create-home chessie \
    && mkdir -p /var/data && chown chessie:chessie /var/data
COPY --chown=chessie:chessie . .
# Exercise the same configured adapter used by HTTP requests and log peak RSS.
RUN python scripts/engine_diagnostic.py
EXPOSE 10000
CMD ["python", "docker_start.py"]

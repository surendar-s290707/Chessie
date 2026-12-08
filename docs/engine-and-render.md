# Engine diagnostics and Render Free

## Verified local diagnosis

On 12 November 2026, `STOCKFISH_PATH` was unset and `shutil.which('stockfish')` returned `None`. The installed binary was an executable ARM64 Mach-O matching this ARM64 Mac. An explicit path produced a real Stockfish 18 UCI evaluation. The failure reproduced here was **executable discovery**, not installation, architecture or evaluation.

The verified path was saved to ignored `instance/stockfish-path.txt`. That local file is excluded from the Docker context, and ignored on Render. Environment configuration takes precedence, followed by this local file, then PATH. Nothing hardcodes a personal machine path in production code.

A probe that raised an unrelated exception before explicit shutdown also waited on python-chess's background thread during interpreter shutdown. The diagnostic and local application entry point now close the engine in `finally`; Gunicorn already closes it in `worker_exit`. A forcibly killed process cannot run cleanup hooks, and the OS reclaims its processes/resources.

**Production failure is not diagnosed.** Render logs, the running service and Linux Docker runtime were unavailable. No claim of a production fix or successful deployment is made.

## Reproduce locally

```sh
python scripts/engine_diagnostic.py
python scripts/engine_diagnostic.py --engine /absolute/path/to/stockfish --verbose
# Optional: saves only after a successful real evaluation; won't overwrite a different path.
python scripts/engine_diagnostic.py --engine /absolute/path/to/stockfish --save-local
```

Exit 0 means a real score was returned, not just that a binary existed. Output includes OS/architecture, resolved executable, actual engine name, White-perspective CP or mate, PV, limits, health result, elapsed time and child peak RSS. Detailed UCI logging is opt-in; it includes positions and should not be published with private analysis. No network access is needed. Install an OS/architecture-compatible binary yourself if discovery reports none.

| Code / stage | What to inspect |
|---|---|
| `engine_unavailable` / discovery | Env var, local config, PATH, file existence and executable bit |
| `engine_unavailable` / process_startup | OS/CPU format, shared libraries, permissions; original OS error in logs |
| `engine_timeout` / uci_handshake | Startup stalls, missing/corrupt evaluation network, CPU/memory pressure |
| `engine_crashed` / handshake or evaluation | Exit status, stderr, OOM events; crash does not prove OOM |
| `engine_protocol` / configuration | Engine supports Threads/Hash options; correct UCI binary |
| `engine_timeout` / evaluation | Search/communication deadline, overloaded host |
| `engine_protocol` / serialization | Missing score or malformed PV/score response |
| `engine_busy` / lock | Existing serialized request; retry, do not spawn another engine |
| `invalid_fen` / HTTP 400 | Full six-field standard-chess FEN and legal position status |

`popen_uci` combines process creation and UCI initialization. OS execution errors are classified as startup; protocol failures/timeouts after launching are classified as handshake. The underlying traceback remains in logs. This is stage attribution, not a diagnosis of the binary's internal fault.

Search settings: one process, one engine thread, **16 MB Hash by default**, 0.25-second search limit and depth ceiling 18. Protocol timeout is 3 seconds; lock acquisition 0.5 seconds. These are operational limits, not chess-strength thresholds. Quick exploration may finish at a shallow depth on Free's fractional CPU. No heuristic fallback. `STOCKFISH_HASH_MB` is configurable (1–128), but raising it on Free is unsafe without measurement.

Evaluation uses full six-field FEN and White perspective. Mate scores remain separate, including mate-zero winner handling. The bar's bounded display scale is not win probability. A FEN cannot encode prior repetition history. Cached genuine results are reused; engine health separately performs a real evaluation with a 30-second successful-check cache. Concurrent checks reuse the managed process. Error responses carry `code`, `stage` and a readable message; timeout is HTTP 504, other engine failures 503. Browser requests are serialized/coalesced and old results cannot replace a newer position.

## Render Free constraints, checked against official documentation

- [Compute plans](https://render.com/docs/compute-plans): Free is 512 MB RAM and 0.1 CPU.
- [Free services](https://render.com/docs/free): idle spin-down after 15 minutes, cold start around a minute, filesystem changes lost on restart/redeploy/spin-down, no persistent disk, Free Postgres expires after 30 days. Free also has monthly usage limits; it is not an always-on production guarantee.
- [Docker](https://render.com/docs/docker), [Blueprint syntax](https://render.com/docs/blueprint-spec): Docker build/start configuration.

SQLite here is **temporary local storage on Free**, not durable cloud persistence. Jobs and cancellation events are process-local. Resume survives a page refresh, and a worker restart only when the underlying filesystem survives. If Render replaces the instance, reload games from the account; in-memory jobs cannot continue asleep. The 24-hour idle / 72-hour maximum TTL is an upper bound, not a retention promise. Browser panel state may remain but cannot reconstruct lost PGNs.

The smallest current alternative is to reload a modest recent sample after a restart, retaining the account/filter report link. A user-managed export/import or an approved durable external database is future work. Neither a paid service nor an expiring Free database was silently added.

## Exact deployment setup — do not deploy without approval

Create a **new** Render Docker Web Service for the repository, named `chessie-free`, plan **Free**, one instance. Build context: repository root. Dockerfile: `./Dockerfile`. Leave Docker command blank (image CMD runs `python docker_start.py`, which drops privileges and execs `gunicorn --config gunicorn.conf.py app:app`). There is no separate Python build/start command. Gunicorn remains one worker/four request threads, no preload. Health path `/healthz`, auto-deploy off, **no disk**.

Use `render-free.yaml` as the Blueprint path when supported, or enter its settings manually. Do not apply the old `render.yaml`: it describes the previous paid disk-backed service and is retained solely to avoid inadvertently deleting an existing disk. No configuration was applied remotely. Do not change/delete a live disk-backed service without a data backup and explicit approval.

| Environment variable | Free value |
|---|---|
| STOCKFISH_PATH | /usr/games/stockfish |
| STOCKFISH_HASH_MB | 16 |
| CHESSIE_DB_PATH | /var/data/chessie.sqlite3 (ordinary ephemeral directory; **not a mount**) |
| CHESSIE_EPHEMERAL | 1 |
| CHESSIE_MAX_GAMES | 200 |
| WORKSPACE_CACHE_SIZE | 1 |
| LOADING_MAX_ACTIVE | 1 |
| LOADING_BATCH_SIZE | 50 |
| CHESSIE_MAX_ARCHIVE_BYTES | 8388608 |
| WORKSPACE_IDLE_SECONDS / WORKSPACE_MAX_SECONDS | 86400 / 259200 |
| PORT | Render-provided |

The image installs the Debian Linux Stockfish package for the image architecture. Its engine version may differ from local Stockfish 18. The Dockerfile checks an actual evaluation and runs the production adapter diagnostic; inspect both build results. Do not copy a macOS binary into this image. Hash, neural networks and process memory all matter.

On a machine with Docker, run the Free profile without a volume:

```sh
docker build -t chessie:free .
docker run --rm --name chessie-free --memory=512m --cpus=0.1 -p 10000:10000 \
  -e CHESSIE_EPHEMERAL=1 -e CHESSIE_MAX_GAMES=200 \
  -e WORKSPACE_CACHE_SIZE=1 -e LOADING_MAX_ACTIVE=1 chessie:free
```

In another terminal:

```sh
curl --fail http://localhost:10000/healthz
curl --fail http://localhost:10000/health/engine
docker stats --no-stream chessie-free
```

Load 50/100/200 games while navigating/evaluating; record peak container memory and response latency. Do not start a second diagnostic engine inside the serving container under a 512 MB cap. Run it separately with `docker run --rm --memory=512m --cpus=0.1 chessie:free python scripts/engine_diagnostic.py`. Recreating the no-volume container should show a clear missing-workspace state, not falsely promise recovery.

### Production evidence still required

Send: (1) Docker build lines for Stockfish installation and diagnostic output; (2) Render runtime traceback around `Stockfish failure stage=...`, including any exit/OOM event and timestamps; (3) `/health/engine` JSON/status; (4) the browser `/evaluate` HTTP status/JSON for a standard starting FEN; (5) actual service runtime/plan and STOCKFISH_PATH value. Do not send workspace bearer tokens, credentials or entire environment dumps. Free services lack shell access, so use build/runtime logs and public health responses. These observations locate installation → discovery → startup → handshake → evaluation → serialization → browser failures without guessing.

## Resource budget and measurements

Planning envelope, not a measured Linux guarantee:

| Component | Target budget |
|---|---:|
| Python/Gunicorn/shared opening book | 90 MiB |
| One engine, including NNUE and 16 MB Hash | 280 MiB |
| One parsed workspace/index and active batch | 60 MiB |
| HTTP archive/JSON/SQLite transient allocations | 40 MiB |
| Remaining margin under 512 MB | approximately 42 MiB |

The 200-game/one-cache/one-loader/8 MiB archive limits are conservative operational choices, not statistical thresholds or hard RSS guarantees. Huge/long PGNs and concurrent cache recovery can exceed the target. An oversized archive fails explicitly without removing earlier batches; the entire oversized month cannot currently be partially parsed. Opening summaries still scan the selected collection; the index is incrementally extended per batch. No archive fetch or PGN reparse occurs on board movement.

Local results (ARM64 macOS, Python 3.9.6, seeded synthetic legal games of up to 80 plies, warm opening trie):

| Games | PGN parse | Prepare/classify | Index | Retained index/records | SQLite write/read |
|---:|---:|---:|---:|---:|---:|
| 50 | .065 s | .839 s | .0126 s | 6.13 MiB | .0035/.0010 s |
| 100 | .131 s | 1.646 s | .0136 s | 11.23 MiB | .0080/.0020 s |
| 200 | .279 s | 3.366 s | .0230 s | 22.12 MiB | .0094/.0029 s |

Duplicate-batch checks took .0037–.0070 s; cleanup .0023–.0052 s. These allocations exclude shared book, Python baseline, archive buffers and engine. **Local Stockfish 18 peaked at 371.38 MiB RSS**, exceeding the proposed engine budget despite Hash=16; real first evaluation/cleanup took about .91 seconds. Lowering Hash does not bound NNUE memory. This local engine would leave little headroom on Free. The Debian image must pass the capped test before claiming compatibility; choose a smaller compatible engine build or reduce product limits only after measuring. No such Linux result is claimed here. The benchmark and diagnostic are reproducible, not live-player performance claims.

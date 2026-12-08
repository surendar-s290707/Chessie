# Hosting decision: Chessie with Stockfish

Official provider documentation checked **17 November 2026**. This is a recommendation, not a migration or deployment. Existing Docker/Render configuration is unchanged; no paid service has been created.

## Recommendation

For a small public internship portfolio, **Railway Hobby with one Docker service and a persistent volume** is the simplest managed alternative to evaluate if a modest monthly budget is acceptable. Keep the existing single-process architecture. For a strict zero-cost budget, **Oracle Always Free Ampere A1** is a stronger memory/storage candidate, conditional on capacity and eligibility, but requires VM administration. Neither recommendation establishes production performance without running the Linux image and load checks.

Render Free can remain a limited demonstration. We have not seen production logs proving OOM or measured this exact Linux image under its memory cap. Its known sleep and storage constraints do not meet durable-workspace expectations, regardless of whether the current engine fits. Paying for Render's smallest plan alone does not add RAM.

## Current options

| Option | Official allowance / cost | Fit and limitations |
|---|---|---|
| Render Free | 512 MB, 0.1 CPU; sleeps after 15 minutes idle; ephemeral filesystem, no persistent disk | Keep only as a limited demo; interrupted jobs and workspace loss must stay explicit |
| Render `1c-2g` (legacy Standard) | 2 GB / 1 CPU, $25/month plus persistent storage at $0.25/GB/month | Least migration work; $7 `0.5c-512mb`/Starter still has only 512 MB |
| Railway Hobby | $5/month minimum including $5 resource usage; charges can exceed this | Docker and volume support suit the current app; propose a 2 GB ceiling, one replica, initial 1 GB volume. A 2 GB ceiling is not 2 GB included for $5 |
| Railway Free | After trial: 0.5 GB RAM and $1 monthly resource credit | Not a memory upgrade from Render Free |
| Oracle Always Free A1 | Current docs: 1,500 OCPU-hours + 9,000 GB-hours/month, equivalent to 2 OCPUs / 12 GB; 200 GB combined boot/block storage | Candidate: one 1-OCPU / 4-GB ARM VM and 50-GB boot volume, inside published quotas. Home-region capacity can be unavailable; idle instances may be reclaimed |
| Hugging Face Spaces | CPU Basic lists 2 vCPU / 16 GB / 50 GB ephemeral hardware at no hourly charge | Current creation rules require a paid plan for Docker Spaces. Do not present it as an unconditional free Flask host; sleeping/ephemeral storage also remain |

Sources: [Render Free](https://render.com/docs/free), [compute plans](https://render.com/docs/compute-plans), [Render pricing](https://render.com/pricing), [Railway plans](https://docs.railway.com/pricing/plans), [resource billing](https://docs.railway.com/pricing), [Railway pricing limits](https://railway.com/pricing), [volumes](https://docs.railway.com/volumes/reference), [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [Spaces overview](https://huggingface.co/docs/hub/spaces-overview). Recheck eligibility, taxes, quotas and dashboard pricing before purchase. Trial credits are not permanent capacity.

Illustrative Railway usage, not a measured bill: average 0.6 GB RAM × $10 + 0.1 vCPU × $20 + 1 GB volume × $0.15 = **$8.15/month**, before egress/tax. The $5 minimum is included rather than added. At 1 GB average RAM the same example becomes $12.15. An engine busy continuously would use more CPU. Check account usage limits before enabling public review traffic.

Oracle's documented idle rule considers a 7-day period with 95th-percentile CPU below 20%, network below 20%, and A1 memory below 20%. Low-traffic portfolio use can meet this condition. Keep backups; do not generate fake load to defeat the policy. VM setup also means maintaining firewall, HTTPS, OS patches and monitoring. ARM needs an ARM Linux image and native packaged Stockfish; copying the local macOS executable will not work.

## Evidence and resource target

Existing local tests measured Stockfish 18 at **371.38 MiB child peak RSS**, with Hash=16 MB. That leaves little room inside a 512 MB container for Python, the opening trie, archives, indexes and request concurrency. This is a macOS observation, not proof about Debian's packaged engine or Render's failure.

The synthetic 200-game parsed/index benchmark retained about 22 MiB incremental Python allocations, excluding the Python baseline, shared book, raw archives and engine. New pattern/graph processing is measured separately in the methodology notes. Allocation tracing is not container RSS, and independently measured peaks must not be added as though simultaneous.

For the next validation target, reserve a **2 GB container** with one Gunicorn worker, four serving threads, one engine thread, 16 MB hash, one active loader and initially 200 games. Planning allowances, not measured guarantees: up to 0.5 GB engine, 0.5 GB application/index/cache, 0.25 GB transient input/report buffers, 0.75 GB headroom. On a VM allow additional RAM for the OS/proxy. Keep the existing bounds until realistic simultaneous load proves room to increase them. Higher memory does not fix slow engine throughput; evaluations remain serialized and exploratory.

## Minimal migration procedure, only after provider approval

1. Back up any existing SQLite database consistently, including WAL handling via SQLite's backup API. Do not overwrite a live or existing mounted database. Decide whether a new empty service or explicit data transfer is wanted.
2. Reuse the repository Dockerfile and its default CMD; it installs native Linux Stockfish, checks UCI evaluation, and starts `gunicorn --config gunicorn.conf.py app:app`. Keep **one replica and one worker**. Listen on the supplied `PORT`; health endpoint `/healthz`, engine readiness `/health/engine`.
3. Attach a persistent volume at `/var/data`; set `CHESSIE_DB_PATH=/var/data/chessie.sqlite3` and `CHESSIE_EPHEMERAL=0` only once persistence is verified. Retain `STOCKFISH_PATH=/usr/games/stockfish`, `STOCKFISH_HASH_MB=16`, `CHESSIE_MAX_GAMES=200`, `WORKSPACE_CACHE_SIZE=1`, `LOADING_MAX_ACTIVE=1`, `LOADING_BATCH_SIZE=50`, and the existing archive-size bound. On Oracle use a host bind mount and a restart policy; configure HTTPS/firewall before exposing the app.
4. Build for the actual target architecture. In a separate capped container run `python scripts/engine_diagnostic.py`. Never start a second diagnostic engine inside a memory-constrained serving container.
5. Verify `/health/engine` and an actual `/evaluate` response, then test 50/100/200-game loading, one review batch and concurrent navigation while monitoring container RSS, CPU and request latency. Test engine crash/error messages too. Existing CI's 512-MB readiness smoke is not a full workload capacity test.
6. Restart the application and replace the container with the same volume: saved games must recover, interrupted jobs must appear paused/resumable, and no duplicate games may appear. Test backup/restore separately. A persistent volume preserves checkpoints, not uninterrupted background execution.
7. Switch the public link only after these checks and explicit deployment approval. Keep the previous service/data until the new service and rollback path are verified.

No production logs, Linux Docker runtime or provider account capacity were accessible for this comparison. The proposed host has not been deployed or benchmarked. Hosting selection and any recurring cost remain the owner's decision.

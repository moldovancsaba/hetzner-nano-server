# Operations and recovery

## Shared inference gateway

Text, Camera image jobs and Pandora now pass through `narimato-gateway`. See [job-router operations](JOB-ROUTER.md#operations-and-changing-assignments). The former standalone moderation service stays disabled. Drain queued work before maintenance; restart loses in-memory jobs. If the gateway opens its upstream-uncertain circuit, inspect/stop unfinished inference before restarting it. The circuit never resets on its own and has no reset endpoint; only a restart of `narimato-gateway` clears it (see [JOB-ROUTER.md](JOB-ROUTER.md#queue-policy-and-resource-management)). Direct native benchmark/generation calls bypass scheduling and should not run alongside production traffic.

## Inspect before changing

```sh
sh scripts/server.sh status
sh scripts/server.sh logs
python3 scripts/healthcheck.py --project classscout
```

Runtime source: server `/opt/narimato-ai/compose.yaml`. Saved local copy: config/compose.yaml. Treat local config as a dated snapshot until compared with the server. Inspect current changes made by other agents before overwriting. Caddy's active source is `/etc/caddy/Caddyfile`; the root-only copy in /opt must be synchronized after changes.

## Maintenance commands (on server)

```sh
cd /opt/narimato-ai
docker compose config --quiet
docker compose ps
docker logs --tail 100 narimato-ollama
journalctl -u caddy -n 100 --no-pager
free -h
df -h /
docker stats --no-stream
ss -lntup
ufw status
```

Restart container: `docker compose restart ollama`. Recreate after config change: `docker compose up -d`. For HTTPS changes: `caddy validate --config /etc/caddy/Caddyfile` then `systemctl reload caddy`. Validate before reload; never print the live config to a shared log. Restart drops active generation; schedule with the owner if applications rely on it.

## Installing tools or models

Use SSH and apt for host packages. Keep application runtimes isolated in Docker. Inspect disk/memory first. Do not expose a new Docker port on all interfaces. Pin image digests, record package/model versions, and test changes using the benchmark before switching consumers. Pulling an extra model uses disk; loading two models would exceed the intended memory plan. Keep OLLAMA_MAX_LOADED_MODELS=1.

New model example (operator chooses a tested small candidate): `docker exec narimato-ollama ollama pull <model:tag>`. Test locally before changing clients. This command is an example, not an instruction to pull unbounded models. Record license, language quality, JSON behavior, memory, output speed, and rollback model ID.

## Update workflow

1. Capture current config, image digest, model ID, and benchmark baseline.
2. Back up persistent data and secrets to owner-approved encrypted storage.
3. Choose a version deliberately; pull it, update the compose digest, validate config, and recreate.
4. Check health, JSON generation, latency, memory and logs.
5. If regression occurs, restore the previous compose digest/config and recreate. Runtime downgrade compatibility with stored models must be tested.
6. Refresh documentation/config snapshots and project integration notes.

No auto-upgrade of the inference container is configured. Unattended-upgrades being enabled does not prove all patches are current. Review host updates and reboot requirements separately. No reboot was performed to test persistence.

## Backup / restore

Important state: `/opt/narimato-ai/`, `/etc/caddy/`, `/var/lib/caddy/` (certificates/ACME state), Docker volume `narimato-ai_ollama`, SSH authorized_keys and relevant firewall configuration. Backups contain secrets; encrypt them and store separately from the server. Stop or otherwise quiesce services when consistency requires it.

Model weights can be downloaded again, but retain model manifests/digests for reproducibility. Do not copy a live Docker volume blindly as proof of a consistent backup. Provider snapshots are separate from application backups. An off-server backup and restore drill have not been implemented for this host (the owner accepted that for now; the Paperclip host has its own, documented in `paperclip/README.md`).

Recover on a compatible ARM64 Ubuntu host: install Docker/Compose and Caddy, restore configs/secrets with ownership/modes, restore model volume or repull recorded model, start Compose, validate Caddy, set firewall, update DNS if needed, issue/restore HTTPS certificates, then run health and task benchmarks. Verify each tenant's key (classscout, habigoal, camera, pandora, paperclip) and rejection of missing/invalid keys before reopening traffic.

## Troubleshooting

- SSH denied: unlock the correct key; check public fingerprint and authorized_keys through the provider console. Do not weaken host verification.
- DNS failure: query both authoritative nameservers; check A record and caches. `curl --resolve chatbotapi.haho.ai:443:2.31.100.246 ...` is diagnostic and does not prove DNS works.
- 401: verify the intended project's LOCAL_AI_API_KEY without displaying it. `/v1` alone is not an allowed route.
- Empty final content: send reasoning_effort none; avoid a tiny cap consumed by reasoning.
- Slow or failed generation: inspect queue, memory, CPU and timeout. Reduce prompt/output and concurrency. Do not repeatedly retry a saturated service.
- TLS error: inspect Caddy logs, DNS, TCP 80/443 reachability, certificate renewal and system time.

SSH accepts only the recorded key and fail2ban is active (see [ACCESS.md](ACCESS.md#key-only-ssh-and-fail2ban-owner-decision-2026-10-30)), but port 22 is still open to any address and the key may log in as root (`PermitRootLogin prohibit-password`). There are no per-key quotas or rate limits, and this host has no off-host backup or restore drill (the owner accepted this for now). These are recorded limits, not hidden guarantees; see [IMPROVEMENTS.md](IMPROVEMENTS.md).

## Context and cache limits

Since 2026-11-29 the gateway also keeps the chat model loaded by itself: while it is idle, not paused and Ollama reports no loaded model, it loads the chat model with the chat profile (checked at start and every 30 seconds; it never unloads another model). After a restart of the model program the model was back 20 seconds after the maintenance pause ended. A host reboot has not been tried. The first request of each kind after a load is still read in full.

Ollama's global default remains 2048. Verified default Granite text profiles for Paperclip, ClassScout, Habigoal and Pandora use 8192 explicitly and cannot be selected by arbitrary client context fields. Keep `LLAMA_ARG_CACHE_RAM=400` and `LLAMA_ARG_CTX_CHECKPOINTS=2` in Compose, and `num_batch` 256 for the 8192 chat profile (all three measured on 2026-11-29, see [the speed record](../benchmarks/chat-speed-20261129/README.md); 128 MiB could not hold one saved chat request); default 8-GiB caching caused repeated-request OOM kills under our 2800-MiB container cap even when one long request succeeded. The original pre-cache Compose snapshot is `/opt/narimato-ai/compose.before-context-cache.yaml`; restoring it can reintroduce that failure. Do not raise context merely by changing the global environment.

The gateway now runs `/opt/narimato-gateway-venv/bin/python`, a Python venv created with `--system-site-packages` to retain apt-installed Pillow, plus pinned `tokenizers==0.22.1` from gateway/requirements.txt. Its verified tokenizer is `/opt/narimato-gateway/tokenizers/granite4-h-1b.json`, SHA-256 `e2bad66439538cb4d5a7580680932432ed9ece9d3b8577e675512bdf11599253`; download source: https://huggingface.co/ibm-granite/granite-4.0-h-1b/resolve/main/tokenizer.json. Tokenizer hash mismatch rejects input. Include this artifact and dependency setup in recovery. The context deployment backup is under `/opt/narimato-ai/context-backup-*`, with prior service/config and private credentials.

Pandora now also runs in the tokenizers-enabled gateway venv, with MemoryMax=192M. Keep chat/context.py alongside its server. Its service uses root-only existing environment credentials and the same password hash. The chatbot context deployment backup includes gateway code/policy, Pandora code/UI and its prior unit. No credential rotation was performed.

## Deployed on 2026-10-31

The defects of the [2026-10-30 review](GAP-ANALYSIS-2026-10-30.md#defects-found-while-checking) that could be corrected in code, and the oldest-touched-first candidate order, were copied to both hosts on 2026-10-31 from commits [1863be3](https://github.com/moldovancsaba/hetzner-nano-server/commit/1863be3) and [8735529](https://github.com/moldovancsaba/hetzner-nano-server/commit/8735529). Before each copy the host file was hashed and matched to an earlier repository version, so nothing was overwritten that the repository did not already know. Replaced files were saved under `/root/backups/pre-fixes-20261031` (inference host) and `/root/backups/factory-pre-fixes-20261031` (Paperclip host, with the three helper scripts); rolling back is copying them back and restarting the same services. No database change is involved: the new `candidate_touches` table is created on first use and older code ignores it.

| Host | Files copied | Restarted | Result checked |
| --- | --- | --- | --- |
| Inference (2.31.100.246), about 08:35 UTC, queue idle | `gateway/server.py`, `gateway/metrics.py`, `operations/monitor.py`, `chat/server.py`, `storage/cleaner.py`, `config/model-storage-policy.json`, `research/collect.py`, `config/tested-models.json` | gateway, monitor, chat (a chat restart ends existing chat sessions); the cleaner and collector run from their timers | `GET /v1/queue` returns the caller's own `per_service_limit` (1 for Paperclip, 4 for ClassScout) and `active_timeout_seconds`; the monitor reads the new field; no alerts, no errors in the journals; the cleaner ran as a dry run in its own state directory (10 models kept, 0 removed) |
| Paperclip (2.29.113.132), 08:37 UTC | `candidates.py` (new), `pipeline.py`, `evidence.py`, `search_workflow.py`, `business_metrics.py`, `publishing.py`, `provision.py` in `/opt/narimato-factory`; `snapshot.sh`, `restore-drill.py`, `configure-slg.py` in `/opt/narimato-paperclip` | `narimato-factory` | The 08:45 queue round stamped five candidates in one transaction and reported normally; the billing line reads the ledger (124 Segmind calls, $0.35 in 24 h); no errors since the restart |

A second Paperclip deployment followed at 09:09 UTC from commit [b9cac4b](https://github.com/moldovancsaba/hetzner-nano-server/commit/b9cac4b), after waiting for the one run in progress to finish: `quality_gate.py`, `company_ops.py`, `operational.py` and `search_workflow.py` in `/opt/narimato-factory` (plus `program_updates.py`, `padel.py` and `engine_ops.py`, which changed only in comments), saved under `/root/backups/factory-pre-gate-20261031`, then `narimato-factory` restarted. It makes the gate switch stop every automatic write and removes the older Padel implementation. Checked: the modules import and the old Padel functions are gone; against the live configuration, in memory only, a reservation is refused with the switch off and accepted with it on (it is on); the 09:15 queue round ran normally and the oldest-touched order advanced; no failed runs and no journal errors. **Not yet seen:** the first engine-routed Padel or Sportolok routine on the new routing (`engine_discovery` for Sportolok, 10:35 UTC) and `padel_discovery` (15:05 UTC).

**Not done:** the cleaner's report pruning and the collector's redirect check run on their next timer runs and have not yet been seen working; the restore drill, the new `snapshot.sh` bundle and `configure-slg.py` were copied but not run; `provision.py` was copied but not run, so the eight unused keys are still in the live `factory.json` (the code ignores them); the files that changed only in comments in [b8be171](https://github.com/moldovancsaba/hetzner-nano-server/commit/b8be171) were not copied, except where a file above also carries them.

## Racket Land: deployed (2026-11-06)

Racket Land replaced Padel Africa on 2026-11-05. On 2026-11-06 the worldwide plain-page rules, link patterns, refused racket directories, the Racket Land wording of `padel.py` and the factory dashboard page, and a Brave locale without country bias for the `padel` kind were released to the Paperclip host (details and backups in [the alignment note](../paperclip/integration/RACKET-LAND-ALIGNMENT.md#status-2026-11-06-deployed-to-the-paperclip-host)). What is left:

1. **Release factory routes with their matching GDS assets and reporting dependencies.** The protected public dashboard serves the deployed GDS build through Caddy; an installation using the factory static route must also set `SOURCE_EXCHANGE_DASHBOARD`. Company metrics use the fixed-company, peer-authenticated reporting socket and read-only native model. Release reporting through `paperclip/ops/deploy_reporting.py` with exact prior hashes and the native idle fence. Preserve active work, factory configuration and writer gates. Recovery captures include the dashboard, private proxy import, reader modules and socket/service configuration. Read `paperclip/BACKUP-POLICY.md` and the dated operational recovery evidence for current verification and limits.
2. Release the files outside the runtime mode on their own: `workflows_setup.py` (the form label reaches Paperclip when its `--activate` command is next run), `provision.py` and the React dashboard build (`CompanyDashboard.tsx`).
3. Add `('ALL','en')` to `source_projects.py` if a Racket Land source project is ever planned.
4. Check the first scheduled `padel` discovery after 09:37 UTC on 2026-11-06 (`search_attempts` status and the places the results come from). No manual paid search was run.

## Install or update the inference host from the repository

`python3 scripts/install_inference_host.py` is the one re-runnable way to bring the inference host (`narimato-chatbot`) in line with this repository. It replaces the single-use `scripts/deploy_*.py` helpers, which stay for history. Load the SSH key as in [ACCESS.md](ACCESS.md) first.

```sh
python3 scripts/install_inference_host.py                 # read-only plan; exit 1 when anything is pending
python3 scripts/install_inference_host.py --apply         # install changed files, no restart
python3 scripts/install_inference_host.py --apply --restart   # also restart what a real change needs
```

It manages 32 files: the gateway and moderation helpers and `config/job-routes.json` and `model-policy.json` in `/opt/narimato-gateway`, Pandora in `/opt/narimato-chat`, the monitor, `storage/cleaner.py` and `research/collect.py` with their JSON, the model-storage policy and Compose file in `/opt/narimato-ai`, the five service units and two timers in `/etc/systemd/system`, and the Caddyfile (from `config/Caddyfile.example`). It also checks the Granite tokenizer against its pinned SHA-256 (and downloads it only when absent) and that the four `/etc/narimato-*.env` credential files exist; it never creates or prints a credential.

- **Plan.** Each file is `OK`, `UPDATE` (the repository is newer), `MISSING`, or `BLOCKED`. A file is blocked when the host copy was edited by hand since the script last installed it, or, on the first run, when it differs by more than comments; review the host copy, then use `--force`.
- **Apply.** Every changed file is staged next to its target, validated (Python compiles, JSON parses, `caddy validate`), copied to `/root/narimato-install-backup-<time>/` and replaced atomically with the old owner and mode. If any step fails the set is undone. The record of what was installed is `/var/lib/narimato-install/manifest.json`.
- **Restarts.** A file that differs only in comments (checked with a syntax-tree comparison, equal JSON, or equal text without comments) is installed with no restart. A change to code, a unit or `job-routes.json` names the service to restart and waits for `--restart`. The gateway is restarted only while it holds the maintenance lease (no active job, empty queue); a restart that fails the health check is rolled back from the backup. Compose changes are installed but never applied: read the diff, then run `docker compose up -d` by hand, because it reloads the model. A Caddyfile change that is more than comments needs `--restart` for the reload.
- **Health after apply.** Gateway, chat and monitor active, both timers active, the gateway and the public `/v1` answering 401 without a key, and Ollama answering 200.

First run, 2026-11-11: 23 files already matched; 9 differed only in comments (`gateway/catalog.py`, `long_context.py`, `usage.py`, `moderation/policy.py`, `server.py`, `operations/alerts.py`, `chat/context.py`, `config/compose.yaml`, `config/Caddyfile.example`) and were installed with no restart. The second run reported all 32 files OK. The Paperclip host has its own check, [../paperclip/README.md](../paperclip/README.md#drift-check-host-against-repository).

Left on the host on purpose and not managed: the retired moderation service and its directory, the older copies of `chat/` and `moderation/` inside `/opt/narimato-gateway`, `server.next.py` and `job-routes.next.json` from the 2026-10-27 deployments, the `*-stage` and `*-update` directories, and `/opt/narimato-ai/benchmark*`. Nothing reads them; clean them up only deliberately.

## Known limitations

Behaviour of the current code, scripts and configuration that is recorded here and not changed. The review's remaining open decisions are listed in the [gap analysis](GAP-ANALYSIS-2026-10-30.md#defects-found-while-checking); the Paperclip-host ones are in [../paperclip/README.md](../paperclip/README.md#known-limitations).

- **The old deploy helpers are single use.** `scripts/deploy_gateway_update.py` is retired and refuses to run without an explicit flag; `scripts/deploy_context_update.py`, `scripts/deploy_chatbot_context.py` and `scripts/deploy_observability.py` check the hash of the live source from when they were written (line 9 of each) and cannot be re-run unchanged. Use [the install script](#install-or-update-the-inference-host-from-the-repository), which installs the cleaner, the collector, the monitor, the units and the timers too. `scripts/deploy_dashboard.py` stays the way to publish the benchmark dashboard.
- **A long conversation can be refused before trimming.** Caddy limits `/chat` bodies to 128KB (`config/Caddyfile.example`) and the chat server applies the same limit. The page allows 30 earlier messages of up to 24,000 characters each, so a very long conversation can be refused with a 413 before the server's token-budget trimming runs.


## Paperclip delivery maintenance — 2026-11-01

Stages 1–4 (search contract, packet renewal, focused evidence and structured program updates) are deployed on the Paperclip host. Runtime source was checked against the prior repository baseline before replacement, staged tests passed (453), and replaced files were retained under `/root/backups/factory-delivery-20261101T084724Z` with subsequent `factory-delivery-*` followup directories. The native program schedule alone was changed to `10,40 * * * *`, Europe/Budapest, preserving its enabled state; the nineteen-routine portfolio and existing budgets remain. Deployment hashes, commissioning starts and live outcomes are in the generated `paperclip/delivery-acceptance-20261101.json` (local and server metadata, no credentials).

Before a factory restart, drain both active ledger runs and pending HTTP handlers: `runs WHERE status='running'` must be empty **and** the factory main PID must have only its main thread under `/proc/PID/task`. A request waiting on a role lock has no running ledger row yet. Confirm the idle condition again before stopping. An interrupted read-only task retains native execution history and can earn a bounded continuation through the existing coordinator; never clear a historical guard or replay a write to compensate. Rollback copies of SQLite are forensic snapshots, not permission to overwrite newer business receipts. Copying old code back cannot undo a catalog write.

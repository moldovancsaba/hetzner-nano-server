# Narimato Paperclip

Prepared 2026-10-27, Europe/Budapest.

Latest dated reviews: [OpenClaw comparison and transfer plan, 1 November](OPENCLAW-GAP-ANALYSIS-20261101.md), [comparison evidence](OPENCLAW-COMPARISON-20261101.json), and [delivery stages 1–4](DELIVERY-20261101.md). These are point-in-time records; use the live dashboard for current work.

Proposed next delivery: [Paperclip–OpenClaw source exchange workflow and implementation plan](INTEGRATION-PLAN-20261101.md), with the [API contract](integration/openapi.json) and [required failure scenarios](integration/acceptance-scenarios.json). Delivery includes live deployment on both systems, NYC activation, recovery verification and operational handover. This interface is a planning artifact and is not enabled.

Open https://paperclip.haho.ai and enter the same secret as Pandora, then press **Open**. No username or second Paperclip login. The initial company is **Narimato**. A local Granite 4 1B Hybrid inference connection is prepared with an 8K total context window. The [source-page factory](factory/README.md) provides five agents (Research Analyst, Content Quality Reviewer, Support Drafter, Publication Coordinator and Search Coordinator) and 19 native routines. Complete ClassScout class and camp listings are published through an [automatic quality gate](factory/WORKFLOWS.md#current-automatic-quality-gate-classscout-auto-v6); the [human-approval flow](factory/PUBLISHING.md) is the mode used when the gate is switched off. No cloud subscription is required for the selected local model. An optional metered Segmind model lane is switched on under a $10 monthly cap ([guide](factory/SEGMIND.md)). Claude and Codex CLIs, Python and Git are already installed in the official image. The existing ClassScout intake credential is connected through a separate root-only service file.

## Local model decision

[Model selection and implementation boundary](MODEL-SELECTION.md): Granite 4 1B Hybrid on the existing chatbot server is selected for a bounded English research/support pilot. The dedicated credential and tested 8K inference profile are provisioned. The source-page worker, budgeted Brave discovery and 19 native routines (17 scheduled, 2 on-demand forms; see [factory/workflows.json](factory/workflows.json)) are deployed. Eligible ClassScout new Classes and Camps listings and scoped contact/content updates use the automatic quality gate (`classscout-auto-v6`); unsupported cases remain held. See [the checks of the current gate](factory/WORKFLOWS.md#current-automatic-quality-gate-classscout-auto-v6) and [Known limitations](#known-limitations) below. Customer replies remain drafts.

## Active local inference profile

Since 2026-11-28 the factory's model is `qwen2.5:7b` on the owner's Mac mini, not the Chatbot API, which answers chats only. The Mac opens a one-way SSH tunnel to this host, and the factory calls the Mac's doorway on `127.0.0.1:11436`: see [mac_model/README.md](mac_model/README.md). It shares the Mac's one-at-a-time model line, so a call can wait; while the Mac is busy or unreachable the research task waits and is retried. Up to 1,024 reply tokens, a 32,768-token context.

Connection metadata is `/opt/narimato-paperclip/local-ai.json` (local copy: local-ai.json); the doorway key is `MAC_MODEL_TOKEN` in root-only `/etc/paperclip-local-ai.env`. It is used by the server-side factory worker and is not embedded in the UI or agent prompts. The old `paperclip` Chatbot API key is still in that file, unused, until the key is removed on the inference host.

The 8K native long test processed 6892 input tokens in 143.260 seconds. A bounded prompt cache (128 MiB at that time) and two checkpoints prevented the repeated-request memory failure seen with default caching. All fourteen existing English structured checks plus native tools passed afterward, without a new OOM kill. Long-run peak anonymous memory was about 1947 MiB, with minimum host available memory about 1390 MiB. These are bounded test measurements, not a load or autonomy certification. See [full evidence](../benchmarks/paperclip-context/README.md).

## Deployment

- Hetzner host `narimato-paperclip`, IPv4 `2.29.113.132`; supplied IPv6 allocation `2a01:4f9:c01d:3025::/64` (no AAAA record provisioned).
- Ubuntu 26.04 LTS, x86_64, approximately 4 GB RAM / 40 GB disk, 2 GB swap added.
- GoDaddy A record `paperclip` → `2.29.113.132`, TTL 600. Authoritative and public resolver checks passed.
- Caddy handles HTTPS with automatic Let's Encrypt renewal and HTTP-to-HTTPS redirection.
- Official Paperclip `2026.1023.0`, source revision `1b4c803816e82b0265c8422e1a804327a7ed8c54`. Immutable image digest recorded in image-metadata.json and server `.env`; no automatic image updates.
- Docker Compose root `/opt/narimato-paperclip`; container `narimato-paperclip`, restart `unless-stopped`, memory ceiling 2800 MiB, 2 CPUs, capped logs.
- Host network is intentional: Paperclip `local_trusted` requires binding to loopback. Paperclip listens only at `127.0.0.1:3100`; PostgreSQL listens only on loopback port 54329. Browser authentication is enforced by Caddy's forward-auth gate before every UI, API and WebSocket request. This is a single-owner shared-password deployment, with Paperclip's local board identity behind the external gate.
- Gate at `127.0.0.1:8088`, systemd `paperclip-access`. Password SHA-256 hash copied securely from Pandora; independent persistent HMAC session-signing key. Secure, HttpOnly, SameSite Strict host-only cookie, 30-day expiry. Login attempts are bounded per IP; unsafe requests require the exact public Origin.
- UFW permits only SSH, HTTP and HTTPS, on both IP families. Docker and Caddy start at boot.

The two servers have independent passwords hashes after provisioning: later Pandora password rotation does not automatically rotate Paperclip. Read the new hash programmatically and update `/etc/paperclip-access.env` when authorized. Keep the signing key unchanged unless deliberately invalidating existing sessions. Never print either environment file or paste a password into shared documentation.

## Persistent data and recovery

`/opt/narimato-paperclip/data` contains embedded PostgreSQL, uploaded files, workspaces and the encryption master key. The root-only Compose `.env` contains persistent authentication/tool-action/agent-JWT signing secrets. `/etc/paperclip-access.env` is root-only and read by systemd.

Paperclip uses one full recovery backup daily at 03:20 Europe/Budapest, retained for seven days on both the server and owner Mac. The separate hourly database backup is disabled. Each archive includes its own newly completed SQL snapshot instead of the rolling history; [BACKUP-POLICY.md](BACKUP-POLICY.md) defines verification, retention and recovery. An initial manual SQL backup succeeded, and the health endpoint reports the backup. `snapshot.sh`, installed at `/opt/narimato-paperclip/snapshot.sh`, takes another SQL backup and writes a mode-600 recovery archive under `/root/paperclip-backups/`, including persistent non-database files and deployment/signing secrets. The live database directory is excluded in favor of SQL dumps. With the factory installed, it also includes its worker/configuration, service unit, the restricted ClassScout, Brave, Segmind, Padel and SLG connection environments and a consistent SQLite backup including publication approvals/receipts. Run it before upgrades. Archives are sensitive. This helper does not prune full archives.

A verified initial recovery archive is stored outside the server at ignored `private/paperclip/initial-recovery.tar.gz`, mode 600. This is a one-time copy, not recurring off-site protection. A separate factory recovery copy is saved after the source-page acceptance pilot. Refresh recovery copies after provider connection or important configuration changes. An isolated PostgreSQL 18.1 restore using the official restore function passed on 28 October, recovering one company, five agents and 32 issues from the 02:11 UTC backup. The temporary cluster was stopped and removed. Since then a Mac LaunchAgent fetches a verified recovery bundle daily (`backup.py`, `scheduled-backup.py`; 7 copies kept locally, 14 on the server), and an isolated full-application restore drill (`restore-drill.py`: SQL, persistent files, secrets, factory SQLite, UI, proxy and gate, with no network egress) has passed; see [factory/WORKFLOWS.md](factory/WORKFLOWS.md). A real replacement-host failover (new machine, public DNS, TLS issuance) remains untested.

For recovery on a replacement server: install Docker/Compose, Caddy, Python aiohttp and UFW; restore the archived deployment/secrets/persistent files with their restrictive modes; start the pinned container and allow it to initialize the database; restore the chosen SQL dump into an empty database using the matching embedded PostgreSQL tools; restart Paperclip, validate/reload Caddy and rerun access checks. Do not overwrite a live production database with an unreviewed restore. For the factory, restore its SQLite snapshot into `/var/lib/narimato-factory/factory.sqlite3`, preserve restrictive ownership for the service StateDirectory, and enable `narimato-factory.service`. Recheck source-page tasks before normal use. Keep the encryption master and signing keys paired with the restored database.

## Operations

Connect with the existing owner key (never copy it into this repo):

```sh
ssh -i /Users/chappie/.ssh/hetzner_ai root@2.29.113.132
cd /opt/narimato-paperclip
docker compose ps
docker compose logs --tail 40
systemctl status paperclip-access caddy --no-pager
```

The host ED25519 key was accepted on first use and saved in the owner's known-hosts file; it was not independently compared with the Hetzner console. Never ignore a changed-host warning.

Validate Compose with `docker compose config --quiet`; the non-quiet form expands secrets. Validate Caddy before reload. Preserve the mounted data and existing `.env` for restart or upgrade. Never use `docker compose down -v` as maintenance.

Public remote agent API calls also require the password gate; external agents/webhooks need a separately designed authentication path. Local agents use loopback directly. Do not create an unauthenticated proxy exception for all `/api` routes.

## Verification

`python3 paperclip/verify.py` reads the Pandora secret from ignored private storage without printing it. It verifies HTTPS, login, wrong-password and spoofed-header refusal, app health, company access, cookie attributes, origin enforcement, real WebSocket connection/refusal, logout cookie clearing and tamper refusal. See verification.json. No full browser visual test or paid provider inference was performed. Company persistence was confirmed after container recreation. Application health is checked by Docker.

Upstream references: https://github.com/paperclipai/paperclip/blob/master/doc/DOCKER.md and https://github.com/paperclipai/paperclip/blob/master/doc/DEPLOYMENT-MODES.md. The installed image is pinned; upstream master may have newer behavior.

OpenClaw alignment, the routine portfolio (18 routines then; 19 with the coordination routine below), structured program gates and verified recovery are documented in [factory/WORKFLOWS.md](factory/WORKFLOWS.md#openclaw-alignment-and-recovery--v6-28-october-2026).

The company now includes a five-minute native coordination routine for durable handoffs and safe evidence recovery. Its scheduled acceptance and stopping rules are in [factory/WORKFLOWS.md](factory/WORKFLOWS.md#autonomous-coordination-system-improvement-28-october-2026).

## Drift check: host against repository

`python3 scripts/check_paperclip_drift.py` compares the files that run on the Paperclip host with their copies here (factory code, the access gate, backup scripts, the source exchange, the watchdog, four systemd units and, with secret header values replaced by `<redacted>`, the Caddyfile and the exchange-dashboard include). It is read-only: one SSH session hashes the host files; nothing is copied and no secret is printed. It needs the SSH key loaded as described in [../docs/ACCESS.md](../docs/ACCESS.md).

Each file is `SAME`, `KNOWN`, `STALE` or `DRIFT`. `KNOWN` means the two sides differ exactly as [drift-baseline.json](drift-baseline.json) records (both hashes and a reason), which is how a repository change that is waiting for a release stays visible. `STALE` (a recorded difference whose host or repository hash has since changed) and `DRIFT` (a difference nobody recorded) exit with status 1, so a hand edit on the host or an unreleased repository edit cannot go unnoticed. After a release, delete the file's entry from the baseline and rerun; `--write-baseline` re-records the current differences with the reason `unreviewed`, which a test refuses to commit. `--strict` also fails on code files on the host that the repository does not map.

Which side is authoritative, as decided on 2026-11-11:

| What | Authority | Why |
| --- | --- | --- |
| Python code of the factory, gate, backup scripts, exchange and watchdog | Repository | The host held no code the repository lacked; its differing files were older or comment-only |
| `factory/factory.json` | Host, minus inert keys | It is live configuration (project ids, exchange scopes, `perplexity_enabled`). The host also carries six settings that no code reads (`growth_mode.active_research_limit`, `growth_mode.campaign`, `max_source_pages_per_task`, `outreach_enabled`, `pilot_brand`, `sales.delivery_enabled`); the repository copy leaves them out, as `tests/test_factory_config.py` requires, and the check ignores them |
| `Caddyfile`, `source-exchange-dashboard.caddy.example` | Host | The repository copy had lost the `/jev/` routes and the exchange routes' order; secret values are never stored here (the ingress header and the exchange read grant) |
| systemd units | Equal | The four units matched byte for byte |

Released on 2026-11-12 (owner approved, factory idle, backups in `/root/op08-backup-20261112`, service restarted and its journal clean): `worker.py` (the repository sets `PRAGMA synchronous=FULL` and adds `/factory` static serving and `/factory/exchange-snapshot`, which the live Caddy answers before the worker, so the public pages did not change) and `snapshot.sh` (the nightly backup now also bundles `/etc/paperclip-perplexity.env`). Open differences after that release: comment-only differences in `catalog.py`, `segmind.py`, `slg.py`, `gate.py` (until 2027-01-01) and `operations/alerts.py` (proved with the syntax-tree comparison of `scripts/check_comment_only.py`); two wording differences (`brave-plan.json`, `local-ai.json`); and two repository-only files (`bridge.py`, `publishing-canonical-gate.json`).

Released on 2027-01-01 (owner approved, backup in `/root/backups/paperclip-pages-20270101`): the access gate with its sign-in page, its refused page and its font, and the rebuilt dashboards in `/opt/source-exchange/dashboard`. The sign-in page is generated from the design system (see [dashboard/README.md](dashboard/README.md)). For a later release install `inter-latin-wght-normal.woff2`, `login.html` and `login-refused.html` in `access/` before `gate.py`, then restart `paperclip-access.service`: the gate reads all three at start and stops if one is missing. The font is the only file the gate serves before sign-in, at `/_access/inter-latin-wght-normal.woff2`. For the dashboards install `dist/assets/` first and `dist/index.html` last. This check does not cover the built dashboards.

Also on the host, outside this repository by design: the JEV workflow and review services (`jev-*` units, `/opt/jev-hitl`, `/opt/jev-workflow`, routed under `/jev/` by the Caddyfile) belong to the JEV project; two ad hoc probes (`learn_engines.py`, `live_inspect.py`) in `/opt/narimato-factory`; an older copy of the exchange unit in `/opt/source-exchange`; and 6.9 MB of finished deployment staging in `/opt/narimato-factory/staging`, which nothing reads and which is left in place.

## Known limitations

Behaviour that exists in the code today and that documentation cannot paper over. The defects of the 2026-10-30 review that could be fixed in code were fixed in the repository on 2026-10-31 (see [the gap analysis](../docs/GAP-ANALYSIS-2026-10-30.md#defects-found-while-checking)); they were deployed to the host on 2026-10-31 ([OPERATIONS.md](../docs/OPERATIONS.md#deployed-on-2026-10-31)). What remains below is either by design or waits for an owner decision. The gate switch now stops every automatic write path, and the older Padel implementation was removed, on 2026-10-31 (deployed the same day; see [OPERATIONS.md](../docs/OPERATIONS.md#deployed-on-2026-10-31)).

- **Releasing one factory module by hand (procedure used on 2026-11-11 for the Perplexity fallback).** The host's `search_workflow.py` and `brave.py` matched the repository's byte for byte, while `worker.py` and `factory.json` did not (the differences are now recorded, see [Drift check](#drift-check-host-against-repository)), so only the changed files are copied and only the one config key is edited. Steps: `sha256sum` the host files against the repository's; confirm the factory is idle (no `runs` row with status `running`, one thread in the main process); copy the previous files to `/root/<change>-backup-<date>`; stage the new files in `/root/<change>-stage` and `py_compile` them there; `install -m 644` them into `/opt/narimato-factory`; write any new root-only env file with mode 600 and add its `EnvironmentFile=-` line to `narimato-factory.service`; insert the config key into `factory.json` without reformatting it and re-read it as JSON; `systemctl daemon-reload` and `restart narimato-factory`; confirm the service is active, the process environment holds the new variable (`/proc/<pid>/environ`, count only), the modules import, and the journal shows no traceback. A failed start restores the backups. `integration/ops/deploy_factory.py` is the reviewed tool for the exchange hooks and does not cover this.
- **One machine identity serves both Racket Land (formerly Padel Africa) and Sportolok.** `factory/engine_ops.py` inherits `token()` from `factory/racket_land.py`, which caches a single module-level token and sends it as the bearer credential to whichever engine origin is configured, including `https://sportolok.vercel.app`. The token request carries the scopes `management:ingest.write management:catalog.read` and no audience, and [WORKFLOWS.md](factory/WORKFLOWS.md) describes Management as the engine behind both, so a per-engine cache would mint the same token twice. A credential rotation must cover both engines. That Sportolok accepts the token was not tested against the live host.
- **Racket Land's worldwide rules are on the host since 2026-11-06.** Racket Land replaced Padel Africa on 2026-11-05. The host accepts plain official pages from any country in the registry, reads their city from the address line, refuses further racket-sport directories, shows the new name on the factory dashboard and searches without a country bias (Brave locale ALL/en for the `racket` purpose; the committed `brave.py` carries the same edit). At 19:33 UTC the identity rename followed: the Paperclip project and routine titles, the `racket_*` workflow kinds, the `racket` search purpose, the `racket_packets` table and the `RACKET_SSO_*` credentials are on the host, and the protocol client id stays `padel-africa` until the exchange scope is re-approved. The repository and the host differ only as recorded in [Drift check](#drift-check-host-against-repository); `worker.py` is ahead in the repository (exchange dashboard work) and not deployed. Details, backups and the remaining steps: [integration/RACKET-LAND-ALIGNMENT.md](integration/RACKET-LAND-ALIGNMENT.md).
- **Expired automatic packets are freshly prepared.** After 48 hours, only never-submitted packets with intact hashes, unchanged briefs and no human decline qualify. `factory/packet_renewal.py` creates bounded, idempotent scheduled successors when historical native execution guards prevent resuming the original. Fresh source, ownership, baseline, quality, daily cap and readback checks still apply. Submitted, uncertain and partial outcomes are protected. Human approval still expires after 48 hours.
- **Structured program checks run twice hourly.** Known structured programs and published providers are included, up to twelve candidates are inspected and three tasks created per round. Existing active checks are preserved. `program_updates_enabled` is checked at queue and execution time; the master automatic-write switch is also enforced. Missing programs are reported, not manufactured.

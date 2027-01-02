# Setup history — 2026-10-26 (Europe/Budapest)

This is dated narrative. Later entries supersede earlier ones and earlier entries are not rewritten, so a figure or default stated in an old entry may no longer hold (for example the retention rule changed from top five and 14 days to top three and 3 days). For the system as it stands read [ARCHITECTURE.md](ARCHITECTURE.md); for a list of changes by day read [../CHANGELOG.md](../CHANGELOG.md).

## Decisions and actions

1. Goal: self-host a small LLM API for Habigoal and ClassScout.
2. Selected Hetzner CAX11, 2 ARM64 shared vCPUs, 4 GB RAM, 40 GB disk, Falkenstein. CAX21/8 GB was suggested for headroom; owner explicitly chose 4 GB for now.
3. Selected Apps -> Docker CE; Hetzner's documented base was Ubuntu 24.04, Docker and Compose preinstalled. Observed Docker 27.5.1 and Compose v2.32.4.
4. Owner generated an Ed25519 key named hetzner_ai and added the public key in Hetzner. Mac IPv6 test using `curl -6 --connect-timeout 10 https://api64.ipify.org` succeeded. Its address is not a fixed allowlist value.
5. Added IPv4 as well as IPv6 because outbound IPv6 from the actual Vercel deployments was not established. IPv4 was a compatibility choice, not proof that Vercel never supports IPv6.
6. Owner created narimato-chatbot at 2.31.100.246. A selected SSH key was visible. No additional volume was needed. Backups were suggested off for initial tests; current provider backup/firewall state was not independently verified via Hetzner's API.
7. Terminal execution initially failed due to local defaults. Using `/bin/sh`, login disabled, cwd `/` restored Mac terminal access. No app terminal was attached; SSH was launched as a fresh local command.
8. SSH public key was accepted but signing needed unlocking. Owner ran `ssh-add --apple-use-keychain ~/.ssh/hetzner_ai`; connection then worked.
9. Inspected memory, disk, listeners, Docker, Compose and running containers. Available memory was about 3.4 GiB, no swap, about 34 GB free before install; ARM64 confirmed.
10. Created /opt/narimato-ai; pulled Ollama image; pinned the downloaded image digest in compose.yaml. Configured loopback port, memory/CPU caps, sequential requests, bounded queue, persistent model volume and rotated container logs.
11. Downloaded qwen3:1.7b and ran native and OpenAI-compatible tests. Installed Caddy from Ubuntu's apt repository. System unattended-upgrades was observed enabled; actual recent patch status was not audited.
12. Enabled UFW allowing TCP 22, 80, 443 for IPv4 and IPv6. Existing SSH continued to work. Docker service itself remains loopback-only; do not assume UFW alone protects future Docker-published public ports.
13. Generated independent random project bearer keys and configured Caddy to permit only models and chat routes with either key. An initial header matcher failed validation; replaced it with a validated expression matcher before reloading. Sanitized current template is in config/.
14. Owner chose chatbotapi.haho.ai and manually created its GoDaddy A record. Observed nameservers ns21.domaincontrol.com / ns22.domaincontrol.com. Early results differed across nameservers/caches. A trusted certificate was issued; direct-IP SNI override tests worked while some name lookups still failed. Later standard hostname tests succeeded.
15. Verified both keys returned HTTP 200 for model inventory, missing auth returned 401, and public authenticated chat returned READY.
16. Created this local operations folder. Copied secrets to restricted private storage without printing them; SSH private identity remains in ~/.ssh.
17. Added only LOCAL_AI_API_KEY with the ClassScout-specific value to its existing ignored .env.local; verified it untracked and file mode 600. Vercel Production was not changed.

## Historical commands

The deployed configuration files capture the current runtime. These were the principal setup commands; do not run them blindly on an already configured server:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/hetzner_ai -C hetzner-ai
cat ~/.ssh/hetzner_ai.pub
ssh-add --apple-use-keychain ~/.ssh/hetzner_ai
ssh -i ~/.ssh/hetzner_ai root@2.31.100.246
mkdir -p /opt/narimato-ai
chmod 700 /opt/narimato-ai
docker pull ollama/ollama:latest
cd /opt/narimato-ai
docker compose up -d
docker exec narimato-ollama ollama pull qwen3:1.7b
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq caddy
ufw allow 22/tcp
ufw --force enable
ufw allow 80/tcp
ufw allow 443/tcp
caddy validate --config /etc/caddy/Caddyfile
systemctl reload caddy
systemctl enable caddy
```

The image initially used latest only to obtain an actual digest. The saved deployment uses that digest, not a floating latest tag. Keys and Caddy config were written programmatically; no secret values belong in command history. Do not recreate or overwrite the SSH identity.

## Sources checked during setup

- https://docs.hetzner.com/cloud/apps/list/docker-ce/
- https://docs.docker.com/engine/install/ubuntu/
- https://github.com/ollama/ollama/blob/main/docs/docker.mdx
- https://github.com/ollama/ollama/blob/main/docs/faq.mdx
- https://ollama.com/library/qwen3:1.7b
- https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx
- https://vercel.com/kb/guide/how-to-allowlist-deployment-ip-address

This is a reconstructed operational history with observed results, not a verbatim terminal transcript. No exact billing total is asserted: screenshots showed EUR 5.99/month before VAT for the plan before later IPv4 selection; verify actual invoice and add-ons in Hetzner.

## Personal chat addition

Added Pandora at /chat/ with the prototype site’s password-only Open flow, at the owner’s request. Dedicated loopback Python service and session cookie protect chat; no project bearer key is embedded in browser code. See CHAT.md for service and validation details.

## Capability benchmark

At the owner’s request, downloaded and evaluated qwen3:0.6b, qwen2.5:1.5b, gemma3:1b, llama3.2:1b, smollm2:1.7b and moondream:1.8b alongside qwen3:1.7b. Kept the existing CPU/memory/context limits, used read-only Atlas access and a single cached attributed OSM lookup, tested one public photo, and restored the original model. Candidate weights remain on disk. See ../benchmarks/capabilities/REPORT.md for full measured outcomes and limits. No production application configuration was changed.

## Separate image analytics and chat evaluation — completed 2026-10-27 Europe/Budapest

At the owner’s clarification, evaluated image analytics independently of chat. Attempted two Gemma 4 E2B packages, then tested and tuned alternative vision candidates within the existing memory cap. SmolVLM2 and Granite Vision completed the image/JSON checks. Ran separate Granite/EuroLLM/Qwen text and language tests and a text-only Ministral attempt. Preserved raw failures, cgroup evidence, settings, scripts, and findings in ../benchmarks/round2/. Failed Gemma weights were removed after metadata preservation; other model weights remain. The original model was restored; public project authentication and services were checked. No image endpoint or production application model change was deployed.

## Language workstream separation

At the owner’s instruction, separated non-English capability management entirely from English chat, structured-task and image recommendations. Preserved original observations and mixed historical runners; created independent English results and Hungarian evidence, a dedicated non-English runner, per-language acceptance guidance and updated agent instructions. No new inference run or production routing/model change was performed for this documentation/scoring correction.

## Additional candidate tests — 2026-10-27

Tested five additional English text variants and six additional image variants sequentially with the same server memory cap and no non-English tests. Downloaded candidate weights were removed after recording resolved metadata and results; original packages were preserved. Ran one separate larger-budget English check for each of two always-thinking candidates. Updated independent English/image rankings and the Round3 report. No model, public endpoint, application environment or routing selection was deployed.

## 2026-10-27: Camera review-assistance API

After independent nine-category testing, the owner accepted imperfect screening as human-review assistance. Added a dedicated LFM2.5-VL 450M worker on loopback 8089, exposed through authenticated `/v1/moderation/*` routes. Dedicated Camera credential stored in protected server/local files; existing project keys preserved. Asynchronous bounded in-memory jobs, input validation/resizing, explicit review-only results, nullable categories, failure states, idempotency and short retention were implemented. No image URL fetching or arbitrary prompt/model selection is exposed.

Installed distribution `python3-pil` (Pillow 10.2.0 at deployment), native systemd worker with 384 MiB cap, and persisted the tested 450M model package. Caddy candidate validation passed before reload; other routes retain their 128 KB limit, moderation requests have a separate 6 MB proxy limit. Source and protected config snapshots refreshed. Unit and public HTTPS end-to-end checks recorded under `results/moderation-api/`; no Camera repository/Vercel integration was deployed. See `docs/CAMERA-MODERATION.md` for contract, examples, credentials, limits, failure handling and operations.

## 2026-10-27: Shared text/image job routing

Added a central authenticated FIFO scheduler for text_chat, image_moderation and image_recognition. Existing ClassScout/Habigoal chat requests and Camera moderation aliases now use it; Pandora's backend also moved to the same gateway. Service permissions and per-tenant job retrieval are enforced; no arbitrary model pull/selection is exposed. Queue bounds, expiry, result retention, idempotency and an upstream-uncertain circuit are explicit. One worker controls unloading/model changes before inference. No runtime CPU/RAM limits were raised.

Cutover used temporary maintenance, private backups, stopped direct-call services, drained models, validated Caddy, enabled narimato-gateway and disabled the legacy moderation worker. Mixed HTTPS testing completed text → moderation → recognition → text without overlap and observed two model switches; compatibility, isolation, JSON text and buffered SSE were verified. Existing Camera aliases and both project authentication checks passed. Twelve unit tests cover serialization, permission boundaries, expiry, capacity, idempotency, model switching, circuit failure, inputs and moderation semantics. No Camera/ClassScout application integration was changed; ClassScout's existing short timeout remains a documented application constraint. See docs/JOB-ROUTER.md and results/gateway/.

## 2026-10-27: Correct text model assignment

The shared queue initially preserved the previously deployed Qwen3 text route, despite Granite 4 1B Hybrid leading the English structured-task benchmark. After the owner questioned the Qwen identity reply, changed text_chat to granite4:1b-h for ClassScout, Habigoal and Pandora; the installed package ID is 7761ae79cab9. Camera's agreed LFM2.5-VL 450M assignments are unchanged. Existing qwen3:1.7b client input is an explicit legacy alias rewritten to Granite so existing ClassScout calls remain compatible; actual response metadata reports Granite. Pandora uses model auto, with a clearer persona instruction. Queue drained before the controlled update; no in-flight work was intentionally discarded. Earlier benchmark reports remain historical evidence rather than current configuration.

## 2026-10-27: Ranking-driven defaults and explicit alternatives

Owner directed defaults to follow the best task-specific ranking after every test round, with alternative installed models exposed to clients. Added a deterministic generated policy sourced from separate English, general-image and moderation evidence, with source hashes, exact tested artifact digests and per-task profiles. Gateway auto selection hot-loads the policy; installed discovery is intersected with task evidence and tenant permissions. Unknown, missing or changed artifacts are blocked instead of pulled or silently substituted. Concrete IDs now select the actual model; the temporary Qwen-to-Granite alias was removed.

General recognition now defaults to the first general-image table entry, LFM2-VL 450M Q8; its exact previously tested package was installed and verified. English remains Granite 4 1B Hybrid; moderation remains LFM2.5-VL 450M under its own ranking. ClassScout's ignored local env now sets LOCAL_AI_MODEL=auto; no tracked ClassScout files or Vercel Production variables changed. Required future test completion steps are in AGENTS.md and docs/MODEL-POLICY.md. Live verification listed 18 installed artifacts, ten text-selectable and six Camera-selectable, and exercised auto text, explicit Qwen 0.6B/1.7B, auto recognition, explicit LFM2.5 recognition and auto moderation through the shared queue.

## 2026-10-27: Continuous discovery, backlog and retention

Owner requested periodic discovery, a testing backlog and storage/training rules, then explicitly confirmed approved curated datasets/labels only and no live Camera/conversation capture for training. Added a daily server systemd metadata collector at 03:30 Europe/Budapest plus up to 15 minutes jitter; first run succeeded across 12 feeds. It stores bounded public metadata/shortlists, not model weights or customer requests. Scope filtering excludes speech/embedding/time-series-only models. A 28-variant tested index and decline records preserve evidence and prevent unchanged repeat tests.

Added the research/testing backlog, independent evaluation gates, future review cadence, metadata-only storage targets and approved dataset manifest example. Removed the two explicitly declined current-environment packages (Qwen3-VL 2B and Ministral 3B) with artifact/evidence audit; no default, active or pinned model was removed. Free disk increased to about 11 GiB. The shared gateway now expires terminal result records after five minutes, clears last-worker references, and provides owner-scoped DELETE acknowledgement/queued cancellation; active inference cannot be unsafely cancelled. No live payload archive, training capture, actual training run, unattended benchmark job or external notification was enabled.

## 2026-10-27: Automatic top-five/recent-demand model cleanup

Owner requested retaining only top-ranked candidates plus models with valid requests in the last two weeks, excluding tests. Implemented top five per job-specific ranking and a 14-day admitted-production-demand window; this replaces static pins/rollback-cache targets. Added content-free durable usage metadata and explicit test markers across verification/benchmark tools. Existing inventory gets one initial 14-day history grace because earlier non-test usage cannot be reconstructed. No model content, prompt, answer, image, result evidence, user ID or tenant ID enters the usage ledger.

An hourly systemd cleaner uses an independent loopback-only maintenance key and gateway lease: it skips busy queues, prevents admission while removing weights, rechecks rank/usage/digest/residency, and records identity/digest before deletion. The lease has a deadline and the operation has a shorter timeout. Validation begun before a cleanup epoch cannot admit stale work afterward; releasing the lease invalidates discovery cache. The first run removed a newly created disposable alias while keeping the source and all protected models. Tests confirmed marked requests do not update production demand, service keys cannot manage cleanup, and active/queued work blocks deletion. All benchmark/decline metadata and approved datasets remain untouched.

## 2026-10-28: broader public-research Camera evaluation

Five working vision artifacts completed separate recognition (32 photographs) and moderation (41 cases) cohorts, with paired robustness and separate count probes. There are 70 distinct primary images across the overlapping cohorts. Public references, frozen label/scorer revisions, exact artifacts, invalid outputs, category misses, baselines, uncertainty and resource evidence are published in [the full report](../benchmarks/vision-evaluation/REPORT.md). No live Camera inputs or training use.

MiniCPM-V 4.6 1B is the recognition default. Qwen3.5 0.8B narrowly ranks first for moderation and uses explicit think=false; English text stays Granite 4 1B Hybrid. The narrow image/moderation comparisons do not establish general superiority or production safety. All 38 final API checks passed, default digests match, both timers/services are healthy, Granite was restored resident, and dedicated temporary server image folders were removed. Free disk was 7.249 GiB; protected weights remain under the top-five/14-day policy.

## 2026-10-29: Round 6 and repository catch-up

The 8K text-context state that had run in production since 2026-10-27 was committed (it had never been in git). Round 6 then evaluated LFM2 1.2B, OLMo 2 1B, SmolVLM2 256M and InternVL3.5 1B: no ranking leader changed, 52 variants are now indexed, and InternVL3.5 1B is recorded as incomplete because of a runner fault rather than as a quality failure. The regenerated policy and refreshed public dashboard were then deployed with the owner's approval and verified through the public API (11/11 checks). See [the Round 6 report](../benchmarks/round6/REPORT.md).

## 2026-10-29: documentation drift corrected

Caddy no longer holds bearer keys and does not authenticate (the gateway does); README, ACCESS and the Camera guide now say so, and the retired moderation worker's commands are marked rollback-only. Alerting, Round 5, the 8K context and the Hungarian route were added to the backlog's delivered list. Owner accepted, for now, having no AI-host backup (OP-02) and the shared latency alert threshold (OP-05).

## 2026-10-29: both hosts patched and rebooted

Pending Ubuntu updates were applied and each host was rebooted once onto its already-installed newer kernel, one host at a time, with the gateway queue idle first. Services, container, firewall, policy id, 20 installed models and a real text job were verified afterwards; downtime was under a minute per host. Docker Engine packages are kept back on purpose and need a separate, planned upgrade.

## 2026-10-29: metered Segmind model lane deployed, switched off

The Research Analyst gained an optional paid lane that can fill missing price and opening hours from the same public page, behind the existing verbatim-quote gate and a durable spend ledger ([guide](../paperclip/factory/SEGMIND.md)). It was deployed to the Paperclip host with `remote_llm.enabled` set to false and no key installed, so production behaviour is unchanged: the 77 factory tests passed on the host's Python 3.14 first, the worker restarted between runs, and the next support, search and two research runs completed normally with no remote tables created. Previous worker, config, service unit and README were backed up in `/root/backups/factory-pre-segmind-20261029` on the host. The owner then supplied a dedicated key, installed root-only in `/etc/paperclip-segmind.env`; the account holds 117.9988 credits and one probe call (0.000884) confirmed the structured-output format and that one credit is one US dollar. The owner then switched it on (`remote_llm.enabled: true`, default limits). A first run on 23 stuck ClassScout drafts moved 20 to ready for review for about $0.07; nine drafts remain at needs_more_evidence, six of them aggregator pages that were deliberately not re-run. The owner's Segmind budget is $10 a month, so the lane is capped at $10 a month and $0.40 a day in `factory.json`. Results and caveats are in [the pilot record](../paperclip/factory/segmind-pilot-20261029.md).

Later the same day the owner decided three things. The Segmind API key that was pasted into a chat is not rotated now; that is tracked as [issue #1](https://github.com/moldovancsaba/hetzner-nano-server/issues/1) in the IDEABANK column of a new project board for this repository, `{hetzner-nano-server} - From IDEA to LIVE` (it had none; its eight Status columns were copied from the other boards). Segmind may use the text requests for training, so its terms are no longer a gate; the research-only role limit and the public-page-only data rule stay in the code. And the lane gets a weekly check and an overspend guard: the company dashboard has a **Segmind model spend** panel (month, day, account balance, last five weeks), and before a call, at most hourly, the lane reads the real Segmind balance and cools down until the first of the next month if the account has spent more than 120% of the $10 cap. Deployed to the Paperclip host after 36 tests passed there on Python 3.14; the service was restarted when no run was in flight; the first live balance reading (117.909 credits) matched the ledger exactly (31 calls, $0.0898 since the starting balance of 117.9988), and the live metrics feed carries the new block. The panel was also rendered in the browser at desktop and 390 px widths, including the cooling-down state with sample data.

## 2026-10-30: shorter model retention window, AI host disk freed

The owner asked for lower-ranked models that had not been used for three days to be deleted. The AI host disk was at 85% because every installed model was protected by the one-time 14-day grace that began on 2026-10-27. The retention window is now 3 days and the grace is 0 (both values in `config/model-storage-policy.json`; the cleaner checks bounds instead of pinning 14, and its tests pass). After a dry run, the hourly cleaner service removed ten models through the gateway maintenance lease, which took the root disk from 85% to 51% and the Ollama volume from 24.7 GiB to 11.6 GiB. Ten models remain: the defaults, every top-three model and three kept by use in the last three days. The public API checks still pass and discovery lists the ten. Details and the list of removed models are in [the cleanup record](AUTO-MODEL-CLEANUP.md#shortened-window-and-end-of-the-grace-2026-10-30).

## 2026-10-30: key-only SSH, fail2ban, and a dashboard that saw a third of the tasks

The owner asked for the two known open items to be fixed. **SSH:** both hosts now take only the recorded key for root (password login off, three tries, 30 s grace) and run fail2ban with an `sshd` jail; it was applied with an automatic revert armed, each host was proved with a fresh key login and a refused password login, and fail2ban banned live probing addresses within minutes. Details in [the access notes](ACCESS.md#key-only-ssh-and-fail2ban-owner-decision-2026-10-30). **Dashboard:** the factory read the Paperclip issue list with one call, which answers only 500 of the 1,530 issues by default (1,000 at most per request). The funnel, task counts, blocked list and the daily digest therefore saw a third of the tasks: the funnel showed 65 drafts against 201 in the database. `issue_pages.py` now pages through the whole list (`limit=1000&offset=…`, stopping on a page that adds nothing) for the dashboard snapshot and the digest; 336 factory tests pass on the Mac and on the host, and the live funnel now shows 198 drafts against 201 in the database (the three left out are `[Factory test]` tasks, excluded by design). It also made one thing visible that the truncation had hidden: publication packet NAR-566 (Kids Dance, Brooklyn Basement Dance Co.) has been `partial` since 2026-10-29 03:05 UTC, a ClassScout write whose public check did not complete and which is marked retryable. It was not touched. The recovery and autonomy planners (`company_ops.issue_rows`) still read only the first 500 issues; changing them would start recovery comments and continuation tasks on about 50 older blocked tasks, so that is left for the owner to decide.

The owner then said "do" to the two open questions. **NAR-566:** the Kids Dance listing was not a failed save. ClassScout never serves an em dash (its rule 474 rewrites "A — B" to "A, B" on every public read), so the factory's exact comparison of the draft with the public record could not succeed for any listing with a dash in its name or description. `publishing.read_time_text` now mirrors that guard for the public comparison only (private data is still compared exactly), with tests for the rule and for a real mismatch still failing. The deployed verifier confirmed the listing read-only, and the factory's own partial-packet recheck then moved the packet to `published` (no catalog write; the task stays in human review). The dashboard now shows 3 published and 0 uncertain writes. **Planners:** `company_ops.issue_rows`, which feeds the recovery round and the autonomy planner, now pages through all issues too. Checked first: all 48 blocked tasks that had been hidden already have a recovery-check row and 21 are already in autonomous recovery, so the change adds visibility, not a burst of new comments or tasks; bounded per-round limits (30 blockers, 4 deliveries) still apply. 338 factory tests pass on the Mac and on the host.

## 2026-10-30: Segmind extended to the editorial-brief step

After a delivery review (about 190 ready drafts, 3 published, 85% of the discovery drafts failing the editorial brief), the owner said "Yes, extend". Two changes, deployed at 09:42 UTC (backup `/root/backups/factory-pre-brief-choice-20261030`, 354 factory tests pass). **Reasons:** the brief step now says which field failed first (name, address, borough, activity, format or neighborhood, with the candidates it found), stored as `gaps` in `commissioning_checks` and shown in the publication queue report, instead of one sentence for all of them. **Segmind:** when only borough, activity or neighborhood is in doubt and the pages name candidates, the metered model may choose between them, and the choice counts only if its quote is on the pages and (for place) next to the street address, after which the deterministic checks run again; the role list widened to `publication` and `quality` for this step only ([guide](../paperclip/factory/SEGMIND.md#editorial-brief-choices-2026-10-30)). The first run over 87 discovery drafts asked about 24, accepted 5 neighborhoods, dropped 2 and got no usable choice for 17, at $0.064; complete briefs went from 12 to 17. The same measurement showed the real limit: 106 of 193 ready drafts carry no search hints and are skipped by the step, and many gaps are list pages or multi-location providers that need a more focused source, which no model choice should settle. One accepted draft is a blog list ("The Best of NYC"), so aggregator pages reaching "ready" is a separate upstream problem.

## 2026-10-30: phone check, age parser, and three guards for wrong briefs

The owner said "Yes, fix both" to the two fixes the delivery review found. **Phone:** the `official_contacts` check compared the draft's `+17184478667` with the page's `718-447-8667` as text; it now compares digits without a leading country code, which was the only failing check on three waiting packets. **Ages:** the parser now reads "ages three to ten", "aged 4 to 11", "ages 3 through 6" and halves such as "ages 2.5-3.5" (exact in months). **Guards added after reading the waiting packets:** a draft whose verified address names a different borough than its brief is held (Nieves Dance Studio had a Brooklyn address and a Bronx brief; The Music Box School a Brooklyn address and a Staten Island brief), a name containing `|` is held as a page title (the Brooklyn Heights Little Gym packet was named "Kids Gymnastics in Brooklyn Heights, NY | Ages 6-12"), and third-party lists and directories cannot become a listing (widening the age parser would otherwise have let a newyorkfamily.com list through). On the 17 complete briefs a dry run on the host gave 7 that normalize (6 not yet published), 3 held for a street address, 2 for ages, 2 for a list source, 2 for a borough conflict and 1 for a page-title name. 360 factory tests pass. Details: [PUBLISHING.md](../paperclip/factory/PUBLISHING.md#source-age-name-and-contact-checks-2026-10-30).

## 2026-10-30: a missing image no longer blocks publication

The diagnosis of the image blocker found one school (Queens Music Academy, two identical blocked runs) whose site offers no usable official photo: three press badges under ClassScout's 180 px minimum height, a 210x140 thumbnail, a price sheet and a logo. The owner decided that a missing image must not block publishing. ClassScout already publishes on a category banner for persisted content cards (its rule 493); the Paperclip workflow was not covered. ClassScout now reads `workflowMetadata.allowCategoryBannerFallback` (local change, not yet released), the factory sends it and accepts only ClassScout's own banner as a marked placeholder (`image_placeholder` in the packet proof), and no longer stops on "Missing official source image". 364 factory tests pass; ClassScout's prepare-review tests (7), typecheck, lint and doc checks pass. ClassScout 0.201.188 went live first (GitHub deployment `success` on Production). A call to its live prepare-review route blocked a listing without the option and approved it on the music banner with it, and wrote nothing. The factory change was deployed afterwards, on 2026-10-30 at 15:56 UTC (backup `/root/backups/factory-pre-banner-20261030`, health ok, host files match commit 3a814b0). Not yet seen live: a real packet prepared on a banner by the queue.


## 2026-10-30: documentation and comment review

The owner reported inconsistent code comments, missing architecture documentation, an obsolete README and no proper release notes, and asked for a deep gap analysis and fixes. Two read-only passes (inference host, Paperclip host and factory) compared every checkable claim in the documents with the code. The README became an entry point with a documentation map; [ARCHITECTURE.md](ARCHITECTURE.md), [BENCHMARKS.md](BENCHMARKS.md), [CODE-CONVENTIONS.md](CODE-CONVENTIONS.md) and [../CHANGELOG.md](../CHANGELOG.md) were added, and about two dozen documents were corrected where they contradicted the code or each other. Every Python file now has a module docstring (52 had none), misleading comments were corrected and non-obvious invariants commented; a syntax-tree comparison shows the changed code files differ from the previous version only in comments and docstrings (one test file, `test_hungarian_api.py`, also had its `unittest.main()` line moved to the end). Behaviour defects found on the way were documented, not changed: they are listed with file and line in [GAP-ANALYSIS-2026-10-30.md](GAP-ANALYSIS-2026-10-30.md), [OPERATIONS.md](OPERATIONS.md#known-limitations) and [../paperclip/README.md](../paperclip/README.md#known-limitations). The servers were not touched, so their copies of the changed files still carry the earlier comments.

## 2026-10-31: defects from the review fixed in the repository

The owner asked for the 22 defects recorded by the documentation review to be fixed. Eighteen were fixed with unit tests, one stays as designed (a single Management machine identity serves both engines) and three wait for an owner decision: whether an automatic-mode packet older than 48 hours should be re-prepared or skip the age check, whether the gate switch should cover program, engine and Padel writes, and whether the older Padel path should be removed (it is still reachable by a flag). Nothing was deployed to either host; [OPERATIONS.md](OPERATIONS.md#deployed-on-2026-10-31) lists what to copy and which service to restart. The per-defect status is in [GAP-ANALYSIS-2026-10-30.md](GAP-ANALYSIS-2026-10-30.md#defects-found-while-checking) and the operator-facing summary in [../CHANGELOG.md](../CHANGELOG.md). Verification was by unit tests only (factory suite 399 tests; `tests/` 130 tests with Pillow installed, one skipped without the tokenizer file); no fix was exercised on a host, and the first restore drill after deployment is the real test of the drill's new measurements.

## 2026-10-31: candidates are worked oldest-touched first

The owner asked for one simple rule against loops: every candidate carries the time the system last touched it, and the system always works on the candidate touched longest ago. Reading the last 24 hours showed why: the publication queue took five ready drafts per half hour newest-first with an offset that moved as drafts changed, and at least 88 of its 231 checks were repeats of a draft it had already examined. `candidates.py` now selects the five (publication queue) or two (evidence recheck) candidates touched longest ago and stamps them in the same transaction, so a candidate that fails or is skipped still goes to the back. The timestamp lives in a new table `candidate_touches` and not in a new `entities` column, so an older worker can still write `entities` and the change can be rolled back. A candidate with no row has never been touched and goes first. Research and quality passes do not touch a candidate; only being selected for work does. Verified by unit tests only (factory suite 409 tests); not deployed. The rule does not make more drafts publishable by itself: a draft with an evidence gap is still examined once per pass and still waits for new evidence, which the earlier list of levers addresses separately.

## 2026-10-31: fixes and the candidate order deployed

On the owner's instruction the 18 defect fixes and the oldest-touched-first candidate order were copied to both hosts. Each host file was first hashed and matched to an earlier repository version; replaced files were saved under `/root/backups/pre-fixes-20261031` (inference host) and `/root/backups/factory-pre-fixes-20261031` (Paperclip host). On the inference host the queue was idle, the gateway, monitor and chat were restarted, and `GET /v1/queue` then returned the caller's own limit (1 for Paperclip, 4 for ClassScout) and the new `active_timeout_seconds`. On the Paperclip host the factory was restarted at 08:37 UTC and the 08:45 queue round stamped its five candidates in one transaction. No errors appeared in any journal afterwards. The restore drill, the new recovery bundle, `configure-slg.py`, `provision.py`, the cleaner's report pruning and the collector's redirect check were copied but not yet exercised; [OPERATIONS.md](OPERATIONS.md#deployed-on-2026-10-31) lists them. The three open decisions (#5, #7, #11) are unchanged.

## 2026-10-31: the gate switch covers every write; the older Padel path removed

Of the four open decisions only #5 (the 48-hour packet expiry) remains. The owner approved the recommendations for #7 and #11. The reasoning: the switch is meant to stop automatic writes, yet program updates, engine intake and publish, and Padel intake ignored it (one engine write had gone out); the single reservation step they all pass through now refuses unless the switch is true, which also routes the refusal to the worker's existing hold handling. The older Padel implementation in `company_ops.py` only ran when the engine flag was off, which production never is, and it had written no packets; the owner's one-source rule decided it. Tests: `test_gate_switch.py` (6) and four replacement tests in `test_company_ops.py`; factory suite 416 tests. Fixed in the repository and listed in [OPERATIONS.md](OPERATIONS.md#waiting-to-be-deployed); not deployed.

## 2026-10-31: gate-switch and Padel changes deployed

On the owner's instruction the changes of b9cac4b were copied to the Paperclip host: the files were hash-matched to earlier repository versions, saved under `/root/backups/factory-pre-gate-20261031`, installed after the one run in progress had finished, and `narimato-factory` was restarted at 09:09 UTC. A reservation against the live configuration, run in memory without touching the real database, was refused with the switch off and accepted with it on; the 09:15 queue round ran normally. The first routine that sends a Padel or Sportolok task through the engine client on the new routing runs at 10:35 UTC (`engine_discovery`), and `padel_discovery` at 15:05 UTC; neither had run when this was written. Only #5 (the 48-hour packet expiry) remains open.

## 2026-10-31: Hungarian round 4 (Phi-4 Mini)

The owner approved testing the one untried small Hungarian candidate. Preflight: Ollama 0.40.11, container cap 2,800 MiB, 18 GB disk free, queue idle; the Q3_K_M GGUF (2.12 GB) was chosen because Q4_K_M (2.49 GB) cannot fit the cap, at the served ctx1024/batch8 profile so the comparison with Qwen3-4B is like-for-like. The first launch stopped at startup because the shared helper script expected sibling files that this layout does not have; nothing had been pulled or changed, so the runner was made self-contained and started again. The model loaded with the correct Phi chat template, answered the first two structured cases incorrectly, and was killed for memory on the third (one OOM kill, peak 2.94 GB), which the runner treats as a stop. The candidate was removed, Granite served again, the cleanup timer was restarted and no alert fired. `config/tested-models.json` was rebuilt and copied to the discovery directory on the inference host, and the public dashboard was republished. No Hungarian default, policy or English route changed. A smaller quantization was deliberately not attempted: two wrong answers on the easiest cases give no reason to expect a pass at the 20/24 gate, and each attempt risks another OOM kill on the production container. [Report](../benchmarks/non-english/hu-round4/REPORT.md).


## 2026-11-01 — Paperclip delivery stages 1–4

The owner authorized implementation of Sportolok search repair, automatic expired-packet renewal, focused research-to-publication conversion and structured program updates. The existing factory architecture and pinned Paperclip image were retained. Runtime source was checked against the previous repository baseline before replacement; staged regression suites passed and rollback copies were retained. Search uses ALL/hu because Brave's web-search enum excludes country HU. Corrected legacy searches enter the same budgeted native queue; neither the cooldown nor the allowance was reset.

Renewals use fresh preparation and a durable ledger instead of ignoring expired evidence or clearing historical native guards. Commissioning exposed non-street model text retained as an address, so ClassScout independent review/publication and branch proofs now exclude those values, recover literal physical evidence and permit narrowly affected unsubmitted contact packets a bounded fresh preparation. Existing submitted/uncertain writes and human declines remain protected. Focused official-page research uses URL/hash deduplication and a three-task root cap; program selection now scans up to twelve candidates, includes known programs/publications and queues at most three checks at :10 and :40 each hour. General support and SLG scope were not changed.

Native cron ticks demonstrated renewal and verified ClassScout business writes. The program and publication routines were also commissioned once through the native run API; these API starts are distinguished from cron acceptance. Dated receipts, source-matching checks, tests and remaining normal evidence holds are recorded in the local generated `paperclip/delivery-acceptance-20261101.json`. No fixture listing, diagnostic Brave request or synthetic inference was used. Reverting code must not restore the predeployment database over newer catalog receipts.

## 2026-11-01 — Paperclip and OpenClaw integration planning

Prepared [the source-exchange workflow and delivery plan](../paperclip/INTEGRATION-PLAN-20261101.md), proposed OpenAPI contract, synthetic examples and required failure scenarios. The design uses outbound Mac synchronization, scoped machine authentication, durable local outboxes/receipts and destination-enforced write coordination. It explicitly requires migration of OpenClaw's existing candidate queue writers before atomic bridge intake can be claimed. Structural contract checks passed; they are not implementation tests or live acceptance. The OpenClaw workspace has a linked implementation handoff and planning ledger entry. No production service, source policy, credential, model, schedule or customer channel changed.

The requested follow-up adds the live exchange explicitly to delivery: install and secure the persistent service, provision separate machine identities, connect both production adapters, activate the bounded NYC feed and return loop, verify natural-run handoffs and recovery, and provide an operational handover. Transport deployment, live exchange acceptance and pilot evaluation are separate milestones. This is a scope update to the plan; production activation was not performed.

## 2 November 2026 source exchange implementation

Added the canonical versioned contract and a durable transport implementation with scoped authentication, exact original-request replay, fenced consumer leases, causal projection, source outbox and isolated fault tests. Operator tools preserve unresolved receipts and require offline reconciliation before restore-generation rotation. Implementation does not itself activate source admission, client business jobs or destination authority.

2026-11-02: implemented opt-in source-exchange factory hooks and protected GDS aggregate results. Metadata-only deployment validates and backs up the existing proxy/service while preserving business workers. Tested the exact staged factory snapshot independently of other local development.

2026-11-02: replaced the company visual bootstrap with GDS views and added bounded delivery history, causal aggregate validation and fair durable source selection. Business activation stays gated.

## 2026-11-06: Racket Land worldwide rules in the repository, not on the host

Racket Land replaced Padel Africa on 2026-11-05: every sport played with any kind of racket, the whole world, new branding. Commit 3c42953 already made the factory validate the new application identity and policy. A read-only study then found that the plain-page path still resolved only a few countries, still required exactly one declared discovery locality, and that task text, dashboards and documents still named the old identity. Branch `racket-land-worldwide` changed that. The decisions: every technical key keeps its name (the project "Padel Africa", the routine titles, `padel_*` workflows, `PADEL_SSO_*`, `padel_packets`) because renaming breaks title matching and stored receipts; the locality list may add a city but never restrict admission; an unreadable city or country leaves the page held; abbreviations the registry does not know are not guessed; new directory domains are matched as whole domains. `brave.py`, `search_workflow.py` and `worker.py` were not touched because the host runs their uncommitted 2026-11-01 versions, so the worldwide Brave locale is described in [the alignment note](../paperclip/integration/RACKET-LAND-ALIGNMENT.md) instead of implemented. Nothing was deployed and the repository does not match the host. (Superseded: the state after 2026-11-11 is in the entry below.)

## 2026-11-11: both hosts checked against the repository
Read-only review over SSH of both hosts with the owner's authorization. Paperclip: the repository is ahead of the host and the host holds no code the repository lacks. The only behaviour differences are `worker.py` (`PRAGMA synchronous=FULL`, and `/factory` routes that the live Caddy answers first) and `snapshot.sh` (also bundles the Perplexity env file); five other Python files differ in comments only, and the units are identical. The decisions: the repository stays authoritative for code; the host is authoritative for live configuration, so `factory.json` (minus six settings no code reads) and the Caddyfile (secret header values redacted) were copied into the repository; nothing was deployed, and the two pending files are tracked in `paperclip/drift-baseline.json` and BACKLOG OP-08. Inference host: 23 of 32 managed files matched byte for byte and 9 differed only in comments; they were installed with the new `scripts/install_inference_host.py`, with no restart. Findings recorded as backlog items rather than changed: the shared gateway queue has no priority between visitor calls and long background jobs (OP-09), one machine token serves two engines (OP-10), and leftover staging and duplicate directories on both hosts (OP-12). A shared ingress header value was printed once in a session transcript (OP-13).

## 2026-11-12: Paperclip release, and every product on the core queue
The owner approved the pending Paperclip release (`worker.py` and `snapshot.sh`; factory idle, backups, clean journal, drift check 91 SAME and 9 KNOWN) and decided that every Chatbot API consumer, the management and Sportolok engines included, uses the one core queue with no priority lanes, capacity to be raised later. The gateway gained the `management` and `sportolok` tenants (own keys, text chat only, the verified 8192 profile) and was restarted under the maintenance lease; both tenants authenticated and completed a test chat. The owner kept the JEV ingress header as it is for now. The project board (`moldovancsaba/projects/77`) is the only tracker for planned work.

The owner then chose technical delivery over model quality: the management and Sportolok engines were switched to the core Chatbot API the same day (rollback: remove `AI_BACKEND` from the daemon env file and restart the daemon). Known gaps: Hungarian is not approved on the 1B model, the host admits about 8.4k characters of page text and 1024 output tokens, and Sportolok brain-memory embeddings have no equivalent. Choosing a better model is the next step.

## 2026-11-28: the Chatbot API is for chat answers only; the chat model stays loaded
The owner ruled that the Chatbot API only helps answer clients (the ClassScout and Management chats); background work belongs on the Mac mini's model. This replaces the 2026-11-12 decision above. **Step 1:** the management and Sportolok daemons went back to the Mac (`AI_BACKEND` off, restarted), and only Paperclip's Research Analyst was paused with Paperclip's own pause; it was the only role that had used the model in the previous 24 hours. Paperclip's key, the other tenants and the other services are still on the host: removing them is a later step that has not started. **Keep loaded:** without background work the model would unload after 30 quiet minutes, so the owner said "Keep it loaded". `gateway/long_context.py` now sends `keep_alive` -1. Installed with the install script, which did not restart while chats were running; the gateway was restarted at 19:40 UTC with the script's own lease and health-check step after two quiet minutes. One test-marked question followed (HTTP 200, 29.5 s, 1,232 prompt tokens); Ollama then reported the model loaded "Forever", container memory 2.135 of 2.734 GiB, no restart or memory kill. Not observed: a quiet spell longer than 30 minutes. After a host or container restart the model loads with the first question. Rollback: restore `'30m'`, reinstall and restart the gateway (host backup `/root/narimato-install-backup-20261128T193443Z`). Observed later that evening: 38 minutes without a job, still loaded.

**Step 2, Paperclip's model on the Mac** (owner: "Start step 2"). The plan said to use the private network. Before connecting, a check showed that joining it would give the new device much wider access to the Mac than this job needs, so the owner chose a one-way tunnel instead. Done: a doorway on the Mac that takes OpenClaw's `.worker.lock` for each call; a server account that can only open `127.0.0.1:11436` (a command, file transfer, another port and forwarding into the host were each tried and refused; `sshd` settings for root were compared and unchanged, with a timed undo armed until a fresh login worked); the Ollama desktop app, which listened on all interfaces, was closed and its start at login disabled. Details: [../paperclip/mac_model/README.md](../paperclip/mac_model/README.md). ClassScout's own public bridge was not touched.

**Quality, ten real source pages** (compared with the facts the old 1B setup had saved for them, so pages may have changed): with the old wording the new model passed 15 facts against 30 on nine pages, because it wrote "Not provided" for missing fields, the schema's length limit cut quotes off, and one repeated field rejected a page. After fitting the wording and dropping blanks and conflicting repeats: 30 against 34, something on every page, names 9 and 9, phones 5 and 5. Both setups saved wrong values: the old one "Skip to main content" as price and hours, the new one a fundraising campaign as an address (publishing's street check drops that one). About the same, not better. The per-fact evidence check is unchanged.

**Verified:** 583 factory tests and 12 doorway tests on the Mac; the factory tests for the changed area on the host's Python 3.14; a call from the factory's environment answered; with the tunnel cut it was told to wait at once and answered again after restore (the day-long task waiting itself is covered by unit tests, not yet seen live). The Research Analyst was resumed at 20:15 UTC; its first real run finished at 20:18 UTC on `qwen2.5:7b` with name and phone saved. Not yet: 20 real tasks, a day of Mac memory. Backup: `/root/backups/factory-pre-mac-model-20261128T195713Z`. The old `paperclip` Chatbot API key is unused and not yet removed.

## 2026-11-29: old background keys removed, two timers off; Camera, Habi and Pandora kept
**Decision.** The earlier plan would have removed the Camera, Habi and Pandora keys too, with no replacement. For Habi that meant more than losing AI answers: its helper checks the Chatbot API when it starts and stops if refused (read in its code, not exercised). The owner said "Keep them and continue", so those three stay as an exception to the chat-only rule.

**Checked before removing.** After 19:07 UTC on 28 November the host saw no request from `paperclip` or `management`; the 7-day records hold none from `sportolok` at all. On the Paperclip host nothing outside old staging copies reads the old key's setting, and the outside health check sends no key. Three Management online apps (management, racket.land, Sportolok) still have `CHATBOT_API_KEY` and `AI_BACKEND` settings in Production (names only were read; the settings were not changed). Their code has four places that can call a model: two admin actions and two scheduled-job addresses that no `vercel.json` schedule calls. In the released code a refused key counts as a temporary fault: a card is postponed and its attempt is given back (read in the code, not exercised on a live app).

**Done.** The `paperclip`, `management` and `sportolok` lines left `/etc/narimato-gateway.env`; the gateway restarted under the maintenance lease (back in 0.5 s). The hourly model cleanup and daily model search timers were disabled, and `TIMERS_ON=()` keeps the installer from enabling or requiring them.

**Verified.** The three removed keys: 401. `classscout`, `habigoal`, `camera`, `pandora`: 200. One test-marked ClassScout-key question through the public address completed in 4.1 s (a short prompt, not a speed measure). The Pandora sign-in page answered 200; no Camera or Habi job was run. Installer health check passed, all 32 managed files match, no monitor alert, the outside check reports reachable, the chat model is still loaded.

**Not done.** No new Management chat key (nothing would use it yet). The Hungarian route stays, because Habi may use it. All 8 models stay on disk (19 GB free) and the public results page stays up. Management's code still has the option to use the Chatbot API; it is now refused.

**Rollback.** Keys: put back `/root/narimato-keys-backup-20261129T085352Z/narimato-gateway.env` and restart the gateway while idle. Timers: `systemctl enable --now narimato-model-cleanup.timer narimato-model-discovery.timer`, and name them in `TIMERS_ON`.

## 2026-11-29: chat answers are faster; the model loads by itself
The owner said "Start step 4". Measured first: the chat model can only continue from saved points, one sat 128 tokens before the end of a request (usually past the shared instructions), and the 128 MiB cache logged that every real chat request was too big to keep (about 176 MiB). **Changed:** `num_batch` 128 to 256 on the 8192 chat profile, which moves the saved point to 256 tokens before the end, and `LLAMA_ARG_CACHE_RAM` 128 to 400. On the same 12 made-up requests the median went from 22.7 to 11.7 s and requests over 28 s from 5 to 2; details, checks and limits are in [the speed record](../benchmarks/chat-speed-20261129/README.md). The gateway now loads the chat model when it is idle and nothing is loaded; the first version of that code could have stopped the only worker on an unexpected error, which its new test showed, and it is guarded. Installed with `scripts/install_inference_host.py --apply --restart --force` (forced because the two settings had first been tried by hand on the host; the host differed from the project only by those edits). Backups: `/root/narimato-speed-backup-20261129/` (settings before the trial) and `/root/narimato-install-backup-20261129T094728Z/`. One model-program restart was used to see the model come back by itself (20 s). All test requests were marked as tests; the host recorded no other request in the hour around the final check.

**Not done:** a lighter model file (needs a download and a new quality test), a bigger server, and any change in ClassScout. The first request of a kind that is not in memory still takes about as long as before.

**Rollback:** set `num_batch` back to 128 in `config/runtime-context-profiles.json`, regenerate with `scripts/promote_rankings.py --write`, set `LLAMA_ARG_CACHE_RAM` to 128 in `config/compose.yaml`, install, run `docker compose up -d` in `/opt/narimato-ai` while idle.

## 2026-12-11: hourly request counts installed on the inference host
The 3 December change to `gateway/metrics.py` (commit `98ce3cf`, issue #15) had been committed but never installed. Installed with `scripts/install_inference_host.py --apply --restart`; the gateway restarted at 09:42:42 UTC and the health check passed.

**Before:** 200,000 event rows (the cap), 184,410 of them HTTP requests, the oldest 19.4 days old. **After, one test-marked question:** its 4 requests went into the hourly counts, only its 3 job events were stored one by one, `/v1/usage` answered, all 32 managed files match, the chat model stayed loaded and the monitor showed no alert. The monitor was not restarted: its alert rules do not read the request totals, and it loads the new file at its next start.

**Not checked:** how far the window grows over the coming days, and the capacity trigger table was not recomputed. **Rollback:** put back `gateway/metrics.py` from `/root/narimato-install-backup-20261211T094240Z` and restart the gateway while idle; the old code ignores the new table.

## 2026-12-11: one day of logs on the inference host too
The owner said "Yes, trim them". [paperclip/log-retention.sh](../paperclip/log-retention.sh) was run on the inference host at 09:48 UTC; the system log had reached back to 26 October (354 MB, 11 MB after). Also removed: the chat model container's log (from 29 November), 41 download and install logs under `/opt`, and the saved kernel start-up messages (from 22 November). Kept: the usage records and one benchmark run log that belongs to its test results. Old configuration: `/root/log-config-before-24h.tgz`.

**More was removed than "older than a day":** the first run also dropped the last day, because one journal file held old and new lines. The log builds up to a full day again by 12 December.

**Checked:** a test-marked question was answered afterwards (6.3 s), the chat model stayed loaded, services are active, no monitor alert. `docker logs --tail` hung on the just-emptied container log until the container wrote again; the command was stopped and chats were not affected. A nightly rule for the kernel start-up messages was added on both hosts. **Not checked:** the first nightly rotation.

## 2027-01-01: new Paperclip sign-in pages and dashboards installed
The owner answered "Yes Please" to putting them on the server. Installed from commit `8889c88` at 11:45 UTC: the gate's font, both sign-in pages and `gate.py`, then `paperclip-access` was restarted; after that the 101 dashboard assets and `index.html`.

**Before:** the live `login.html` equalled the repository's previous copy and `gate.py` differed from it only in comments, as recorded. The live dashboard was the build of 3 November; builds are not kept in Git, so it was not compared byte for byte. **After:** the service is active with a clean journal; every installed file matches the tested build. From outside, the sign-in page and its font answer 200, `/`, `/factory/` and `/factory/exchange/` lead to sign-in, `/api/health` answers 401, and `login.html` and `gate.py` are not served.

**Dashboards after sign-in:** nobody signed in during the release; the nine browser tests pass on the same files. The owner was then asked whether the live dashboards look right and answered "Yes". After that the five older asset files were deleted from `/opt/source-exchange/dashboard/assets`; they are in the backup.

**Drift check after the release:** every released file the check covers is the same on both sides. It still fails on three factory files this release did not touch: `catalog.py` (host copy of 14 December, recorded difference outdated), `net.py` (host copy of 28 October, older than the repository) and `playtomic_work.py` (not on the host). They need a review of their own. Reviewed the same day: `catalog.py` differs only in a comment; `playtomic_work.py` is installed and equal in `/opt/narimato-playtomic`, where the check did not look and now does; `net.py` is a real difference, the 23 November page-reader fix that the factory never received. It was installed later that day (next entry).

**Rollback:** copy `access/gate.py` and `access/login.html` from `/root/backups/paperclip-pages-20270101` back to `/opt/narimato-paperclip/access` and restart `paperclip-access`; copy `dashboard/assets/` and then `dashboard/index.html` back to `/opt/source-exchange/dashboard`.

## 2027-01-01: page-reader fix installed in the research factory
The owner said "Yes, install the fix and merge". The factory's `net.py` still failed with an `AttributeError` on a page with an empty `<meta property>`, `<meta name>` or `<script type>` attribute; the Playtomic job got the fix on 23 November. Both versions were tried on such tags: the old one fails, the new one reads them. All 615 factory tests pass.

Installed at 13:16:25 UTC, after the one running task had finished and the factory was idle; `narimato-factory` restarted once, answers its health check and logged no error at start. How many pages the old version had failed on was not counted.

**Rollback:** copy `/root/backups/factory-net-20270101/net.py` to `/opt/narimato-factory/net.py` and restart `narimato-factory` while idle.

## 2027-01-01: why finished factory tasks ended up blocked, and the fix
**Problem:** about 10 of some 950 runs a day failed at the very end. Paperclip answered the closing update with HTTP 500 and the factory's retry with 409 "Issue run ownership conflict"; the task stayed `blocked` with the agent. 254 tasks were left in that state between 1 November and the fix (an earlier count of 163 covered only the time since 18 December).

**Cause:** the closing update also unassigned the agent whose run was still active. Paperclip then stops that run: it ends the bridge process first and afterwards locks the task and then the run. The ended process lets the same run finish in parallel, and that insert into `workspace_operations` locks the run and then the task. Each waits for the other until the one-second lock limit. The lock view of a separate copy showed exactly this pair. The retry added on 2026-11-06 cannot help, because the run has lost the task by then. The database pool is not the cause: 92 of 145 live failures happened with one factory run active.

**Fix (`worker.py`, `finish_task`):** `done` and `blocked` are set without touching the assignee, the run ends by itself, and a background step then gives the task to the reviewer with the run's own credential. It leaves a task alone when its status, agent or run has changed. If the factory stops within those seconds, the task keeps its final status and only stays assigned to the agent. Runs now end as `succeeded` in Paperclip instead of `cancelled`.

**Tested** on a separate copy of the live version (2026.1023.0) with invented data, never on the host:

| Hand-offs (`done`, `blocked`, failed source) | Old | New |
|---|---|---|
| With a 60 ms delay added inside the conflict | 10 of 32 lost | 0 of 120 lost |
| At normal speed | 1 of 120 lost (stand-in worker, `done` only) | 0 of 120 lost |

All 240 tasks of the new code ended with the reviewer and in the right status. At normal speed the sample is too small to prove a rate of zero; the delayed run is the evidence, together with the absence of any stopped run. All 622 factory tests pass.

**Limits:** `in_review` without an approval card still uses the old single update, because Paperclip accepts it only together with its reviewer; that was 8 results in the last 13 days. Separately, 16 tasks created at the same instant froze the copy: all ten database connections waited for another one. This was not seen on the host and is not changed here.

**Installed** at 19:24:49 UTC after the owner's "Yes", from commit `c332f34`, while the factory was idle; `narimato-factory` restarted once, answers its health check and logged no error. The first four real runs all ended as `succeeded` in Paperclip: two `done` tasks went to the reviewer, and two evidence holds stayed with their agent as designed. Four runs cannot show the new failure rate; compare it after a few days. The tasks already blocked are untouched.

**Rollback:** copy `/root/backups/factory-handoff-20270101/worker.py` to `/opt/narimato-factory/worker.py` and restart `narimato-factory` while idle.

## 2027-01-01: review of the 254 tasks the hand-off fault left blocked
The review itself was read only. **137 routine tasks:** every one of the 14 routines has completed since its newest blocked task. **117 one-off tasks:** each had saved its result before the closing update failed (37 quality reviews, 38 publication or contact checks, 21 searches, 17 research drafts, 4 support tasks), so nothing has to be redone. Three of the support tasks (NAR-37621, NAR-54225, NAR-55953) were meant to be held for a missing venue address and stay blocked. The other 251 could be closed.

**Closed:** after the owner's "Close the 251 tasks", all 251 were set to `done` and given to the reviewer between 21:00 and 21:24 UTC, four as a trial first. Each was checked just before for being unchanged and without a run. Afterwards none is blocked, no closed task or parent of one ran again, and the 21 factory runs in that time completed. 2,308 other tasks remain blocked, the three holds included; they were not reviewed. The previous state of every closed task is in `/root/backups/blocked-close-20270101/before.json`.

**Mistake during the review:** at 20:47:41 UTC a stop command for the review script matched `worker.py` too and stopped `narimato-factory`, `jev-evidence`, `jev-hitl` and `jev-review-broker`. All four were started again at 20:48:14 (33 seconds). No factory run was active and none failed. Stop a helper by its process number, never by a name pattern.

**Reading comments is expensive:** `/api/issues/<id>/comments` took 6 to 15 seconds per task on the host; `/activity` carries the same result snippet in at most 1.5 seconds.

## 2027-01-01: review of the other 2,309 blocked tasks
The review itself was read only. Each task is counted once. "Same subject" means the same catalog provider, else the same publication name, else the same source URL.

| Group | Tasks |
|---|---|
| Routine task; the same routine has completed since | 31 |
| Same subject succeeded in a later task | 118 (1 with a packet awaiting approval) |
| Older repeat of a newer blocked task on the same subject | 841 (11 with an open packet) |
| Provider is already listed | 18 |
| Open: venue, street or provider identity not confirmed | 854 |
| Open: age range, price or timetable missing | 183 |
| Open: website unreadable or refuses automated access | 104 |
| Open: search failed | 46 |
| Open: other check not passed | 92 (22 with a packet awaiting approval) |
| Technical failure or never ran | 14 |
| Listing hidden on purpose | 8 |

The first four groups without an open packet, 996 tasks, need no further work. They did not all succeed, so an older repeat should be closed as cancelled, not as done. Tasks with an open packet must stay.

**Growth:** 36 to 68 tasks a day of the last two weeks are still blocked. The recovery round rechecks at most two blocked tasks at a time, so the pile grows. New contact checks are also created for a provider whose previous check is still blocked.

**Separate small fault:** 38 coordination runs since 16 November failed with "unable to open database file", one of them on 2027-01-01 at 21:31 UTC, after the hand-off fix. The routine succeeds on its next round. The cause was not established; a brief collision with another program opening the same database is likely.

The grouping is in `/root/backups/blocked-review-20270101/groups.json`.

**Closed:** after the owner's "Close the 996 tasks", 830 older repeats were set to `cancelled` and 166 tasks to `done`, all given to the reviewer, between 22:00 and 22:22 UTC; five as a trial first. Each was checked just before for being unchanged, without a run and without an open packet; none was skipped. No closed task or parent of one ran again, and the 27 factory runs in that time ended without a failure. 1,314 tasks remain blocked: the 1,313 kept and one new. The previous state and the reason for each closed task are in `/root/backups/blocked-review-20270101/before.json`.

## 2027-01-02: fewer repeats of held checks
**Measured on the factory's own history since 28 October:**

| Repeat of a held check | Solved | Not solved |
|---|---|---|
| Venue check, run again at once with the same method | 4 (each only found more pages to check) | 385 |
| Same venue page queued again | 0 | 53 |
| Contact check, same page, usually two to four weeks later | 47 | 309 |
| Contact check, another page | 7 | 36 |
| Listing, another page | 25 (13 published) | 91 |
| Listing, same page | 3 | 24 |

**Change:**
- `autonomy.py`: a venue check earns its automatic repeat only if it ran before the current method was released (`CONTRACT_SINCE`; move it together with the version). Research keeps its one repeat, because its model answers vary.
- `venue_identity.py`, `engine_ops.py`: `page#top` counts as the same page, and a page whose latest check is held is not queued again. The recovery round still watches held pages for changes.
- `company_ops.py`, `retire_repeats`: repeats of contact checks and listings stay, because they do succeed. The recovery round closes the older held one as cancelled, at most ten per round, and only if it has no open packet, search or successor and nothing changed.

**Limits:** Paperclip refuses an agent's close once a task belongs to the reviewer, so held venue checks are not tidied up; they are only no longer repeated. When an older listing task with another page is closed, that page is no longer watched for changes.

**Tested:** 634 factory tests pass, 12 of them new. On a separate Paperclip copy a real recovery worker closed the two older checks of one provider and left the newest, another provider and the venue checks alone. A dry run on the live list, with closing switched off, chose four tasks, each with a newer held one, and no venue check qualified for a repeat.

**Expected effect (estimate):** about 10 fewer of the roughly 45 tasks a day that stay blocked: 142 venue repeats in the two weeks before. Closing older contact checks and listings adds at most about 4 a day, probably less: in the dry run 11 of 15 older ones had to stay open. First-time checks that lack evidence are not changed.

**Installed** at 02:23:17 UTC on the owner's yes, with no run active; the service came back healthy. The previous files are in `/root/backups/factory-repeats-20270102/old` on the host.

**First seven hours** (to 09:18 UTC): 7 recovery rounds closed 10 older repeats, all confirmed cancelled; no automatic repeat was created; no run failed and the service did not restart. 20 runs ended blocked. Only one of them was a venue check, minutes before this count, so the daily effect still has to be measured. The drift check shows no difference from the repository.

# Shared Playtomic venue job

OpenClaw owns Playtomic collection and publication. Paperclip's Hetzner research worker receives the entire URL manifest in chunks of up to 100 over a restricted authenticated SSH command. Uncollected URLs wait until their archived evidence arrives. SQLite records the canonical URL, source revision, lease, and result sequence. An interrupted review becomes eligible after its lease expires. Replaying an acknowledged source revision does not reopen work.

For each archived entry the worker identifies exact-address candidates and, when an official website and address are already available, checks that the venue name and street can be corroborated. It honors robots rules and stays on the venue's own host, refusing Playtomic and common directory hosts. Results are returned to OpenClaw for review and do not write to any destination catalog.

The dedicated system account is `narimato-playtomic`. Install the worker and its `net.py` dependency at `/opt/narimato-playtomic`, the exchange entry point as an executable, and enable `narimato-playtomic.timer`. Its private SQLite state is `/var/lib/narimato-playtomic/queue.sqlite3`. The OpenClaw connector key is restricted to the exchange entry point, which drops to the dedicated account and accepts only the `exchange` command. Check the timer and the worker's counts with `systemctl status narimato-playtomic.timer` and `journalctl -u narimato-playtomic.service`.

Pause server processing by disabling the timer and stopping the service. Preserve the queue. If rebuilding the server queue, replay the OpenClaw archive with `python3 playtomic_shared.py resync` before enabling the timer. Recreated pending work is idempotent and already returned evidence remains in OpenClaw's private state.

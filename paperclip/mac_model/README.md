# Paperclip's model: the Mac mini

Paperclip's research calls run on the Mac mini's local model. The Chatbot API answers chats only (owner rule, 2026-11-28).

```
factory worker (Paperclip host)  ->  127.0.0.1:11436 on that host
        <- SSH tunnel that the Mac opens, one way ->
doorway.py on the Mac (127.0.0.1:11436)  ->  waits in the model line  ->  Ollama 127.0.0.1:11434
```

| Part | Where | Started by |
| --- | --- | --- |
| Doorway | `doorway.py`, this directory | launchd `ai.narimato.mac-model-doorway` on the Mac |
| Tunnel | `/usr/bin/ssh -N -R` | launchd `ai.narimato.mac-model-tunnel` on the Mac |
| Server account | `mactunnel` on the Paperclip host, `/etc/ssh/sshd_config.d/60-narimato-mactunnel.conf` (copy: `mactunnel.sshd.conf`) | created once |
| Doorway key | Mac `~/.config/narimato/mac-model-doorway.token`; host `MAC_MODEL_TOKEN` in `/etc/paperclip-local-ai.env` | both root or owner only, never in Git |
| Tunnel key | Mac `~/.ssh/narimato_mac_model_tunnel` (no passphrase, so it starts unattended) | |
| Logs | `~/Library/Logs/narimato-mac-model-doorway.log` and `-tunnel.log` | time, status and duration only, no text |

## Rules the doorway keeps

- One kind of request: non-streaming `POST /api/chat` on `qwen2.5:7b`, at most 60,000 characters of text and 1,024 reply
  tokens, plus `GET /health`. It sets the context size (32,768) and keep-alive itself, as the Mac's other model users do,
  so the model is not reloaded.
- One request at a time, and only while it holds OpenClaw's `.worker.lock`. OpenClaw's rules require every model user to
  take that line. It waits up to 270 seconds for it.
- `mac_busy` and `mac_unavailable` mean wait and retry. The factory leaves the task waiting, five minutes between tries,
  for up to 288 tries (a day). A rejected source page and an unreachable Mac are never mixed up.

## What the server account can do

Open `127.0.0.1:11436` on the Paperclip host, nothing else. On 2026-11-28 these were tried with the tunnel key and
refused: running a command, file transfer, forwarding another port, and forwarding from the Mac into the host's own
Paperclip program.

## Check, stop, undo

```sh
launchctl list | grep ai.narimato.mac-model                      # both with a pid
launchctl bootout gui/$(id -u)/ai.narimato.mac-model-tunnel      # cut the link; research tasks wait
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.narimato.mac-model-tunnel.plist
```

To go back to the old model step: restore `worker.py` from the host backup `/root/backups/factory-pre-mac-model-*` and
restart `narimato-factory`. That sends research to the Chatbot API again, which the owner's rule forbids, so ask first.
To remove the link: bootout both launchd jobs, then on the host delete the drop-in file, reload `ssh` and delete the user.

## Limits

- If the Mac is asleep, offline or restarting, research waits. Nothing else in Paperclip needs the model.
- The line is shared. OpenClaw holds it for whole jobs (about four minutes each), so a research call can wait that long.
- Quality on real pages was compared once, on ten pages, on 2026-11-28. See `docs/HISTORY.md`.

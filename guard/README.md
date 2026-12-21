# Apply a reviewed request

Use a private staging directory separate from the stopped target. Place
replacement files under `files/` with the same relative paths. Existing
parent directories are required. Write `request.json` with a `sha256`
object mapping every relative filename to its lowercase SHA-256 digest.
Verify the manifest independently, then create an empty `READY` file.

Run `python3 guard/core_apply.py STAGING TARGET` first. Add `--apply` only
after review. A single writer replaces each file atomically and reverses
completed replacements on a caught copy or verification failure. Success
consumes READY. Use an independent backup for power loss or disk failure.
This requires trusted directories and exclusive access throughout.

Smoke-test the Seatbelt template with
`sandbox-exec -D WORKSPACE="$PWD" -f guard/gateway.sb.example /usr/bin/true`.
The profile imports macOS system rules. Review them before adding the
specific runtime, gateway executable and loopback endpoints you need.

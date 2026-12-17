# Troubleshooting

## ADS connection refused / timeout

- Runtime actually running? Usermode Runtime service up, PLC in RUN (ADS state
  5), not CONFIG (15) or STOP.
- Route exists both ways? XAE System → Routes; for a separate target, the
  target needs a route back to your PC's AmsNetId.
- Correct AmsNetId and AMS port (PLC commonly 851)? NetId is six bytes,
  commonly IP + `.1.1`.
- Firewall: TCP 48898 (ADS), UDP 48899 (discovery), TCP 8016 (Secure ADS) —
  allowed on LAN/Tailscale only, never from the internet.
- Trial license expired? Runtime stops after 7 days; renew the trial in XAE.

## `runtime_collect` works but `io_live` flags everything

Expected until slave/symbol collection lands: the collector currently returns
ADS state/device info with empty task/slave/axis detail, so topology boxes
appear missing live. Use exported snapshots for full Phase 2 diagnostics.

## Impact analysis says YELLOW for everything

Without a diff, changed-section classification defaults to yellow by design.
Pass `--git-range` or a unified diff so declaration vs implementation can be
inferred.

## Tests fail on Windows paths

Run from inside `expansion/` (`python -m unittest discover -s tests`). Path
confinement rejects paths outside allowed roots — pass the project folder
explicitly rather than relying on the current directory.

## GitHub push rejected: private email (GH007)

Commit with your GitHub noreply address:
`<id>+<login>@users.noreply.github.com` (Settings → Emails shows it).

## XAE will not activate configuration

- Usermode Runtime selected (`tcpkg config set -n xarMode -v UM`) if you have
  no Beckhoff hardware.
- Trial licenses generated for the functions your project uses (TF/TE list in
  each example project's README).
- Another TwinCAT version's runtime already bound to the target — check the
  target system selection in XAE.

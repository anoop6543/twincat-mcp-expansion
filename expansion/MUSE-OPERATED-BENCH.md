# Muse-operated TwinCAT bench

Goal: Viswa guides in chat; Muse does everything else.

## Recommendation: Azure Windows VM, Muse-operated, deallocated when idle
- Size: Standard_B2ms (2 vCPU, 8 GB), Windows Server 2025, West US.
  About $0.0912/hour running; deallocated, only disk + IP bill,
  roughly $13/month. At 40 test-hours/month total is about $17;
  at 100 hours about $22. Always-on would be about $80, so Muse
  deallocates after every session and on a nightly schedule.
- Why Azure over the cheaper VPS hosts: full API/CLI control. Muse can
  provision, start, deallocate, snapshot, resize, and firewall the VM
  from this Linux VM with a scoped service principal. Contabo/OVH are
  cheaper always-on but weak on automation; Muse has no direct RDP
  tool, so GUI-dependent hosts break the "you handle everything" rule.
- Hetzner stays the best Muse-operated Linux host (API token, SSH,
  snapshots, about EUR 7/month) and becomes the second box later if we
  attempt Beckhoff RT Linux; it cannot replace the Windows XAE bench.

## Access architecture (no public RDP, no public ADS)
- Azure NSG: deny all inbound except Tailscale (UDP 41641) and, only
  during first setup, RDP from Viswa's IP.
- OpenSSH Server on Windows, key-only, Muse's existing ed25519 key.
- Tailscale on the VM and this Muse VM; ADS 48898 only over Tailscale.
- Azure Run Command as break-glass if SSH/Tailscale breaks.

## What Muse does end-to-end
1. Provision VM, disk, and NSG via Azure CLI/API in the resource group
   Viswa created (a principal scoped to one group cannot create it),
   strip the default internet-open RDP rule so only Tailscale UDP 41641
   is inbound, and set a 10:00 UTC (02:00 PST) auto-shutdown backstop.
2. Bootstrap via Run Command + SSH: Git, Python, Cursor, Tailscale,
   OpenSSH, clone fork + standalone package, run 47 tests.
3. Install TwinCAT via tcpkg CLI (silent, no-prompt):
   tcpkg config set -n xarMode -v UM
   tcpkg install TwinCAT.Standard.XAE -y
4. Create sample PLC project with TwinCAT automation interface scripts,
   build, activate config, start Usermode Runtime.
5. Run runtime_collect over ADS, Phase 1/2 operations on the real
   project, report results in chat.
6. Snapshot golden image; deallocate VM; nightly cron verifies the VM
   is deallocated so compute never bills overnight.
7. Weekly: remind Viswa to renew the 7-day trial license (captcha).

## What only Viswa does (one-time, about 15 minutes)
1. Azure account/subscription with payment method (or confirm existing).
2. Create resource group `twincat-bench-rg` (West US 2), then a service
   principal scoped to that group only; enter its secret through Muse
   secure entry, never in chat.
3. Free myBeckhoff account; enter credentials through secure entry.
4. Approve the budget cap (suggest $30/month alert, hard stop review).
5. Weekly 1-minute trial-license captcha in XAE (Beckhoff requires a
   human; Muse will remind and verify after).

## Guardrails
- Service principal scoped to the bench resource group, nothing else.
- Muse asks before: deleting the VM/disk, resizing up, exceeding the
  budget cap, or any download/activate to a non-bench target.
- No employer code on the bench. ADS writes stay red/human-only.

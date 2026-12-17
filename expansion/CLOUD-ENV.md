# Cheapest worthy cloud environment for TwinCAT MCP testing

## Recommendation
One Windows VPS, 4 vCPU / 8 GB RAM / 100+ GB NVMe, Windows Server license
included, US region: Contabo or OVHcloud class, roughly $16-20/month
(verify at checkout; prices checked Dec 2026 from secondary sources).
Run everything on that one box:
- TwinCAT Package Manager -> TwinCAT.Standard.XAE + XAR in UM (Usermode)
  mode. XAE engineering is free; runtime uses the renewable 7-day trial
  license for testing.
- Cursor, Git, Python 3.12, Tailscale.
- This repo (Phase 1/2 + security + ADS collector) cloned from the fork.
- ADS reachable only over Tailscale. No public RDP, no public 48898.

Why not Linux-first: Beckhoff RT Linux still needs a Beckhoff account,
their RT image, and a separate Windows XAE machine to engineer/download.
That is two machines and an unsupported VM install, so it costs more and
proves less. Add an RT Linux target later as a second, small box once the
Windows side works; our collector already speaks ADS to it.

Why not Azure/AWS: same 4 vCPU/8 GB Windows is roughly $65-290/month
depending on instance family; Lightsail Windows 8 GB is about $74/month.
Fine if you want mainstream billing, poor value for a test bench.
Hourly stop/start on Azure/AWS can cut this to a few dollars for
occasional test days, at the cost of setup friction each session.

Zero-cost alternative: your existing Windows PC with Usermode Runtime +
Tailscale. $0, but not always-on and mixes with your daily machine.
Keep employer code off whichever box you choose.

## Setup sequence (about 60-90 minutes, mostly downloads)
1. Create VPS (Windows Server 2022/2025, US region), strong admin password,
   enable provider firewall: allow RDP only from your IP initially.
2. RDP in, run bootstrap.ps1 from this package (Git, Python, Cursor,
   Tailscale, clone, run our 47 tests).
3. Join Tailscale, then close public RDP; use Tailscale IP from then on.
4. Create free myBeckhoff account, download TwinCAT Package Manager,
   install TwinCAT.Standard.XAE, set xarMode UM, activate 7-day trial.
5. Create sample PLC project (MAIN + FB + GVL), activate config, start
   runtime, confirm ADS state RUN.
6. From this VM or the VPS: runtime_collect against 127.0.0.1.1.1,
   then Phase 1/2 operations against the real project files.
7. Snapshot the VPS once green; that snapshot is the golden bench image.

## Monthly cost summary
- VPS: ~$16-20. TwinCAT: $0 (free XAE + trial runtime). Cursor: existing
  subscription. Tailscale: free tier. Total: about $20/month.

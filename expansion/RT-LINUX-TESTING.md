# Testing against Beckhoff RT Linux (TwinCAT runtime for Linux)

## What is proven today (simulator)
- `ads_client.py`: our read-only ADS client (no write methods exist).
- `ads_sim.py`: AMS/TCP simulator, clearly not TwinCAT.
- `runtime_collect.py`: probe -> ReadState -> DeviceInfo -> Phase 2
  diagnostics, tested end-to-end over a socket (47 tests total).
- Run it: `python -m runtime_collect --simulate --host 127.0.0.1 --net-id 127.0.0.1.1.1`

## What a real test needs
1. A Beckhoff RT Linux target: officially a Beckhoff IPC with the Beckhoff
   RT Linux image (Debian-based, PREEMPT_RT kernel, UEFI). Community
   reports show the image booting in VMs and the user-mode runtime running
   without EtherCAT/timing guarantees; Beckhoff supports none of that.
2. A Beckhoff account: the image download and the package server both
   require it. Runtime install on the target:
   `sudo apt install tc31-xar-um`, then `systemctl status TcSystemServiceUm`.
   Package-server credentials go in `/etc/apt/auth.conf.d/bhf.conf` on the
   target; delete that file before shipping anything.
3. An ADS route from this machine to the target and back, plus firewall
   access to TCP 48898 (ADS). RT Linux defaults to nftables drop, opening
   SSH, HTTPS, Secure ADS 8016, and UDP discovery.
4. A PLC project downloaded from XAE (Windows) so symbols exist.

## Then one command
```powershell
python -m runtime_collect --host <target-ip> --net-id <target-ip>.1.1 --project C:\Projects\Machine
```

## Next integration steps after first real contact
- Symbol upload (index group 0xF00C) with hardened parsing: nested length
  fields from the runtime are untrusted input.
- Task/slave/axis detail into the snapshot so Phase 2 diagnostics run on
  live data, not exports.
- Secure ADS (8016, TLS) support before any non-bench use.

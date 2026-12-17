# Local TwinCAT Setup (Windows + Cursor)

Goal: a personal bench where Cursor can build example projects, run the MCP
server against a real runtime, and verify the expansion on real data. Personal
projects only — no employer code on this setup or in this repo.

## 1. Accounts

- Free **myBeckhoff** account (beckhoff.com) for TwinCAT Package Manager
  downloads. Keep the password in a password manager, never in git or chat.

## 2. Install TwinCAT

- Install **TwinCAT Package Manager** (`tcpkg`), sign in with myBeckhoff.
- Engineering (XAE) is free. For a bench without Beckhoff hardware, use the
  **Usermode Runtime** so the PLC runs as a Windows process:

```powershell
tcpkg config set -n xarMode -v UM
tcpkg install TwinCAT.Standard.XAE -y
```

- Runtime testing uses renewable **7-day trial licenses**. Activation requires
  entering a security code in XAE (human step, weekly). Set a reminder; an
  expired trial stops the runtime, it does not damage the project.
- If your employer machine is managed, check IT policy before installing.
  Prefer a personal machine or VM for this fork.

## 3. First project

1. Create a TwinCAT project in XAE (or open an example from
   [example-projects.md](example-projects.md)).
2. Activate the configuration, start the Usermode Runtime, log in, start PLC.
3. Note the target **AmsNetId** (commonly your IP + `.1.1`) and confirm the PLC
   runtime AMS port (commonly 851).

## 4. ADS route

- ADS needs a route both ways between the engineering PC and the runtime. On a
  single bench PC, XAE usually creates the local route for you.
- For a separate target (IPC, VM, RT Linux): add the route in XAE
  (System → Routes) or via the target's route dialog; discovery uses UDP 48899,
  ADS/AMS TCP is 48898, Secure ADS is 8016.
- Firewall: allow ADS only on your LAN/Tailscale interface. Never port-forward
  48898/8016/RDP to the internet.

## 5. Verify with the expansion

```powershell
cd expansion
python -m unittest discover -s tests -v          # expect 47 tests, OK
python -m runtime_collect --host <target-ip> --net-id <target-ip>.1.1 --project C:\Projects\Machine
```

Expect: probe reachable, ADS state `RUN`, device info with TwinCAT version,
Phase 2 diagnostics over the collected snapshot. `io_live` will flag topology
boxes that have no live slave detail until symbol/slave collection lands — that
is a known gap, not a bench failure.

## 6. RT Linux target (optional, later)

Beckhoff RT Linux is Debian-based, officially for Beckhoff IPCs, and needs a
Beckhoff account for the image/package server (`tc31-xar-um`, service
`TcSystemServiceUm`). Community reports run it in VMs without EtherCAT/timing
guarantees; Beckhoff supports none of that. Engineering still happens in XAE on
Windows. See `expansion/RT-LINUX-TESTING.md`.

"""Collect a Phase 2 snapshot from a live TwinCAT runtime over ADS.

Usage against Beckhoff RT Linux / TwinCAT/BSD / Windows XAR:
  python -m runtime_collect --host 192.168.1.10 --net-id 192.168.1.10.1.1
Add --project to run io_live diagnostics against the project topology.
Read-only: state + device info only in this phase.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys

from ads_client import AdsClient, AdsError
from phase2 import axis_health, io_live, task_health
from security import redact


def probe_target(host: str, port: int = 48898, timeout: float = 3.0) -> dict:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"host": host, "port": port, "reachable": True}
    except OSError as exc:
        return {"host": host, "port": port, "reachable": False, "error": str(exc)}


def collect_snapshot(host: str, net_id: str, port: int = 48898,
                     target_port: int = 851) -> dict:
    with AdsClient(host, net_id, target_port=target_port, port=port) as client:
        state = client.read_state()
        info = client.read_device_info()
    return {
        "target": host,
        "ams_net_id": net_id,
        "ads_state": state["ads_state_name"],
        "device": info,
        "tasks": [], "slaves": [], "axes": [], "alarms": [],
        "note": "State/device collected live over ADS. Task/slave/axis detail "
                "needs symbol upload, next integration step.",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="twincat-runtime-collect")
    ap.add_argument("--host", required=True)
    ap.add_argument("--net-id", required=True)
    ap.add_argument("--port", type=int, default=48898)
    ap.add_argument("--project")
    ap.add_argument("--simulate", action="store_true",
                    help="Run against the local ADS simulator (not real TwinCAT)")
    args = ap.parse_args(argv)

    sim = None
    port = args.port
    if args.simulate:
        from ads_sim import AdsSimulator
        sim = AdsSimulator(port=0)
        port = sim.start()
    try:
        probe = probe_target(args.host, port)
        if not probe["reachable"]:
            print(json.dumps({"probe": probe}, indent=2))
            return 1
        snapshot = collect_snapshot(args.host, args.net_id, port=port)
        report = {"probe": probe, "snapshot": snapshot,
                  "task_health": task_health(snapshot),
                  "axis_health": axis_health(snapshot)}
        if args.project:
            report["io_live"] = io_live(args.project, snapshot)
        print(json.dumps(redact(report), indent=2))
        return 0
    except AdsError as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 1
    finally:
        if sim:
            sim.stop()


if __name__ == "__main__":
    sys.exit(main())

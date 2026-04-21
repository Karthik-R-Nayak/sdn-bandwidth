#!/usr/bin/env python3
"""
quick_test.py  —  Simulated SDN Bandwidth Test (no root / no OVS needed)
═════════════════════════════════════════════════════════════════════════
Uses iperf3 on loopback with synthetic topology metadata to demonstrate
the full analysis pipeline when Mininet cannot be started (no root, CI env).

For REAL Mininet testing use:  sudo python3 run_tests.py

Usage:
    python3 quick_test.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import subprocess, json, time, socket, threading, statistics
from datetime import datetime
from analyser import full_report

R="\033[0m";B="\033[1m";CY="\033[96m";GR="\033[92m"
YL="\033[93m";RD="\033[91m";BL="\033[94m";DIM="\033[2m"

BANNER = f"""
{CY}╔══════════════════════════════════════════════════════════════════════╗
║   SDN Bandwidth Quick-Test  (loopback simulation, no root needed)    ║
║   Topologies: Linear · Star · Tree · Mesh · Ring                     ║
║   For real Mininet test run:  sudo python3 run_tests.py              ║
╚══════════════════════════════════════════════════════════════════════╝{R}
"""

# ── simulated topology host-pair metadata ─────────────────────────────────────
SIMULATED_TOPOLOGIES = {
    "linear-TCP": {
        "pairs"   : [("h1","h2"),("h2","h3"),("h1","h3")],
        "protocol": "tcp",
        "note"    : "Linear chain: h1-s1-s2-s3-h3, hosts at ends",
    },
    "star-TCP": {
        "pairs"   : [("h1","h2"),("h1","h3"),("h2","h4"),("h3","h4")],
        "protocol": "tcp",
        "note"    : "Star: all hosts connected to central switch s1",
    },
    "tree-TCP": {
        "pairs"   : [("h1","h2"),("h3","h4"),("h1","h3"),("h2","h4")],
        "protocol": "tcp",
        "note"    : "Tree: depth=2 fanout=2, 4 leaf hosts",
    },
    "mesh-TCP": {
        "pairs"   : [("h1","h2"),("h1","h3"),("h2","h4"),("h3","h4")],
        "protocol": "tcp",
        "note"    : "Full mesh: every switch connected to every other",
    },
    "ring-TCP": {
        "pairs"   : [("h1","h3"),("h2","h4"),("h1","h4")],
        "protocol": "tcp",
        "note"    : "Ring: switches form a closed loop",
    },
    "star-UDP": {
        "pairs"   : [("h1","h2"),("h1","h3")],
        "protocol": "udp",
        "note"    : "Star UDP — jitter & loss measurement",
    },
}

BASE_PORT = 5301

# ── iperf3 helpers ────────────────────────────────────────────────────────────

def _srv(port, stop):
    p = subprocess.Popen(["iperf3","-s","-p",str(port),"-1"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stop.wait(timeout=25); p.terminate()

def _run_iperf3(port, dur, proto, parallel):
    stop = threading.Event()
    t = threading.Thread(target=_srv, args=(port, stop), daemon=True)
    t.start(); time.sleep(0.4)

    cmd = ["iperf3","-c","127.0.0.1","-p",str(port),
           "-t",str(dur),"-P",str(parallel),"--omit","1","-J"]
    if proto == "udp":
        cmd += ["-u","-b","0"]

    r = subprocess.run(cmd, capture_output=True, text=True, timeout=dur+15)
    stop.set(); t.join(timeout=3)
    try:
        return json.loads(r.stdout)
    except Exception:
        return None

def _extract(data, proto):
    try:
        end = data["end"]
        if proto == "tcp":
            bps  = end["sum_received"]["bits_per_second"]
            retx = end["sum_sent"].get("retransmits", 0)
            return dict(throughput_mbps=bps/1e6, retransmits=retx,
                        jitter_ms=0.0, lost_packets=0, total_packets=0, loss_pct=0.0)
        else:
            s    = end["sum"]
            bps  = s["bits_per_second"]
            lost = s.get("lost_packets",0)
            pkts = s.get("packets",1)
            return dict(throughput_mbps=bps/1e6, retransmits=0,
                        jitter_ms=s.get("jitter_ms",0.0),
                        lost_packets=lost, total_packets=pkts,
                        loss_pct=(lost/pkts*100) if pkts else 0.0)
    except Exception:
        return None

def _intervals(data):
    try:
        return [sum(s.get("bits_per_second",0) for s in iv.get("streams",[]))/1e6
                for iv in data.get("intervals",[])]
    except Exception:
        return []

# ── run simulated topology ────────────────────────────────────────────────────

def run_simulated_topology(topo_key, meta, port_base, dur=5, parallel=1):
    proto  = meta["protocol"]
    pairs  = meta["pairs"]
    print(f"\n{B}{BL}  ── {topo_key} ──{R}")
    print(f"  {DIM}{meta['note']}{R}")

    results = []
    for i, (src, dst) in enumerate(pairs):
        port = port_base + i
        print(f"  {DIM}Testing {src} → {dst} ({proto.upper()})...{R}", end="\r", flush=True)
        raw = _run_iperf3(port, dur, proto, parallel)
        metrics = _extract(raw, proto) if raw else None
        if not metrics:
            metrics = dict(throughput_mbps=0.0, retransmits=0, jitter_ms=0.0,
                           lost_packets=0, total_packets=0, loss_pct=0.0)
        samples = _intervals(raw) if raw else []

        results.append({
            "src": src, "dst": dst,
            "src_ip": "10.0.0.x", "dst_ip": "10.0.0.y",
            "protocol": proto, "parallel": parallel,
            "duration": dur, "samples": samples,
            **metrics,
        })
        bw = metrics["throughput_mbps"]
        c  = GR if bw > 50 else YL if bw > 10 else RD
        print(f"  {src} → {dst}  {c}{bw:.2f} Mbps{R}                 ")

    return results


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    print(BANNER)
    print(f"  {B}Host      :{R}  {socket.gethostname()}")
    print(f"  {B}Started   :{R}  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  {B}Topologies:{R}  {len(SIMULATED_TOPOLOGIES)}")
    print(f"  {B}Mode      :{R}  Loopback simulation (iperf3 on 127.0.0.1)")
    print(f"\n  {YL}To run against real Mininet topologies:{R}  "
          f"{B}sudo python3 run_tests.py{R}\n")

    all_results = {}
    port = BASE_PORT
    t0   = time.time()

    for key, meta in SIMULATED_TOPOLOGIES.items():
        results = run_simulated_topology(key, meta, port, dur=5, parallel=1)
        all_results[key] = results
        port += len(meta["pairs"]) + 1

    elapsed = time.time() - t0
    print(f"\n  {DIM}Total test time: {elapsed:.1f}s{R}")

    out_dir = "./results"
    os.makedirs(out_dir, exist_ok=True)
    full_report(all_results, output_dir=out_dir)


if __name__ == "__main__":
    main()

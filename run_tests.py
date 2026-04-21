#!/usr/bin/env python3
"""
run_tests.py  —  SDN Mininet Bandwidth Measurement Suite
═════════════════════════════════════════════════════════
Spins up each topology in Mininet, runs iperf3 between host pairs,
tears down the network, then produces a full terminal analysis report.

Usage:
    sudo python3 run_tests.py [OPTIONS]

Options:
    --topo    linear|star|tree|mesh|ring|all   (default: all)
    --proto   tcp|udp|both                     (default: tcp)
    --dur     test duration in seconds         (default: 5)
    --streams parallel iperf streams           (default: 1)
    --bw      link bandwidth Mbps              (default: 100)
    --delay   link delay  e.g. 5ms             (default: 5ms)
    --loss    link loss % e.g. 0               (default: 0)
    --pairs   max host-pairs to test per topo  (default: 4)
    --out     output directory                 (default: ./results)
    --cli     drop into Mininet CLI after tests

Must be run as root (sudo).
"""

import os
import sys
import time
import argparse

# ── must be root ─────────────────────────────────────────────────────────────
if os.geteuid() != 0:
    print("\033[91m[ERROR] This script must be run as root: sudo python3 run_tests.py\033[0m")
    sys.exit(1)

# ── path setup ────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mininet.net     import Mininet
from mininet.node    import OVSController, OVSSwitch
from mininet.link    import TCLink
from mininet.log     import setLogLevel
from mininet.clean   import cleanup

from topologies.linear_topo import LinearTopo
from topologies.star_topo   import StarTopo
from topologies.tree_topo   import TreeTopo
from topologies.mesh_topo   import MeshTopo
from topologies.ring_topo   import RingTopo
from iperf_engine            import run_all_pairs
from analyser                import full_report

# ── ANSI ─────────────────────────────────────────────────────────────────────
R  = "\033[0m"; B  = "\033[1m"; CY = "\033[96m"
GR = "\033[92m"; YL = "\033[93m"; RD = "\033[91m"
BL = "\033[94m"; DIM= "\033[2m"

BANNER = f"""
{CY}╔══════════════════════════════════════════════════════════════════════╗
║       SDN Mininet Bandwidth Measurement & Analysis Suite             ║
║       Topologies: Linear · Star · Tree · Mesh · Ring                 ║
║       Engine: iperf3 (fallback: iperf2 via Mininet)                  ║
╚══════════════════════════════════════════════════════════════════════╝{R}
"""

# ── topology registry ─────────────────────────────────────────────────────────
TOPOLOGY_REGISTRY = {
    'linear': {
        'cls'   : LinearTopo,
        'kwargs': lambda a: dict(n_switches=3, bw=a.bw, delay=a.delay, loss=a.loss),
        'desc'  : 'Linear chain  (3 switches, 3 hosts)',
    },
    'star': {
        'cls'   : StarTopo,
        'kwargs': lambda a: dict(n_hosts=4, bw=a.bw, delay=a.delay, loss=a.loss),
        'desc'  : 'Star          (1 core switch, 4 hosts)',
    },
    'tree': {
        'cls'   : TreeTopo,
        'kwargs': lambda a: dict(depth=2, fanout=2, bw=a.bw, delay=a.delay, loss=a.loss),
        'desc'  : 'Tree          (depth=2, fanout=2, 4 leaf hosts)',
    },
    'mesh': {
        'cls'   : MeshTopo,
        'kwargs': lambda a: dict(n=4, bw=a.bw, delay=a.delay, loss=a.loss),
        'desc'  : 'Full mesh     (4 switches, 4 hosts)',
    },
    'ring': {
        'cls'   : RingTopo,
        'kwargs': lambda a: dict(n=4, bw=a.bw, delay=a.delay, loss=a.loss),
        'desc'  : 'Ring          (4 switches, 4 hosts)',
    },
}


# ── single topology benchmark ─────────────────────────────────────────────────

def benchmark_topology(name, entry, args, protocol):
    """Create network, run iperf, tear down, return results."""
    topo_cls    = entry['cls']
    topo_kwargs = entry['kwargs'](args)

    print(f"\n{B}{BL}  ── Building: {name.upper()} ({protocol.upper()}) ──{R}")
    print(f"  {DIM}{entry['desc']}{R}")
    print(f"  {DIM}bw={args.bw}Mbps  delay={args.delay}  loss={args.loss}%  "
          f"streams={args.streams}  duration={args.dur}s{R}")

    topo = topo_cls(**topo_kwargs)
    net  = Mininet(topo=topo,
                   controller=OVSController,
                   switch=OVSSwitch,
                   link=TCLink,
                   autoSetMacs=True,
                   waitConnected=True)
    try:
        net.start()
        print(f"  {GR}✔  Network started — {len(net.hosts)} hosts, "
              f"{len(net.switches)} switches{R}")

        # Brief wait for OVS to populate flow tables
        time.sleep(2)

        # Connectivity check
        print(f"  {DIM}Running pingAll to verify connectivity...{R}", flush=True)
        loss = net.pingAll(timeout=2)
        if loss == 0:
            print(f"  {GR}✔  Connectivity OK (0% loss){R}")
        else:
            print(f"  {YL}⚠  Ping loss: {loss:.0f}% — some flows may be missing{R}")

        # iperf tests
        print(f"  {DIM}Running iperf3 tests ({args.pairs} pair(s))...{R}", flush=True)
        results = run_all_pairs(
            net,
            duration   = args.dur,
            protocol   = protocol,
            parallel   = args.streams,
            max_pairs  = args.pairs,
            use_iperf3 = True,
        )
        print(f"  {GR}✔  {len(results)} pair test(s) complete{R}")

        if args.cli:
            from mininet.cli import CLI
            print(f"\n  {YL}Dropping into Mininet CLI — type 'exit' to continue.{R}")
            CLI(net)

        return results

    except Exception as e:
        print(f"  {RD}✖  Error during benchmark: {e}{R}")
        return []
    finally:
        net.stop()
        cleanup()
        print(f"  {DIM}Network stopped.{R}")


# ── argument parser ───────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(
        description='SDN Mininet Bandwidth Measurement Suite',
        formatter_class=argparse.RawTextHelpFormatter
    )
    p.add_argument('--topo',    default='all',
                   help='Topology: linear|star|tree|mesh|ring|all  (default: all)')
    p.add_argument('--proto',   default='tcp',
                   help='Protocol: tcp|udp|both                     (default: tcp)')
    p.add_argument('--dur',     type=int,   default=5,
                   help='iperf test duration in seconds             (default: 5)')
    p.add_argument('--streams', type=int,   default=1,
                   help='Parallel iperf streams                     (default: 1)')
    p.add_argument('--bw',      type=int,   default=100,
                   help='Link bandwidth Mbps                        (default: 100)')
    p.add_argument('--delay',   default='5ms',
                   help='Link delay e.g. 5ms                        (default: 5ms)')
    p.add_argument('--loss',    type=float, default=0,
                   help='Link loss %%                                (default: 0)')
    p.add_argument('--pairs',   type=int,   default=4,
                   help='Max host-pairs to test per topology        (default: 4)')
    p.add_argument('--out',     default='./results',
                   help='Output directory for reports               (default: ./results)')
    p.add_argument('--cli',     action='store_true',
                   help='Drop into Mininet CLI after tests')
    return p.parse_args()


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    setLogLevel('warning')   # suppress Mininet INFO spam
    args = parse_args()

    print(BANNER)
    print(f"  {B}Configuration:{R}")
    print(f"    Topology  : {args.topo}")
    print(f"    Protocol  : {args.proto}")
    print(f"    Duration  : {args.dur}s per test")
    print(f"    Streams   : {args.streams}")
    print(f"    Link      : {args.bw} Mbps / {args.delay} delay / {args.loss}% loss")
    print(f"    Max pairs : {args.pairs} per topology")
    print(f"    Output dir: {args.out}")

    # Decide which topologies to run
    if args.topo == 'all':
        selected = list(TOPOLOGY_REGISTRY.keys())
    elif args.topo in TOPOLOGY_REGISTRY:
        selected = [args.topo]
    else:
        print(f"\n{RD}Unknown topology '{args.topo}'. "
              f"Choose from: {', '.join(TOPOLOGY_REGISTRY)} or 'all'.{R}")
        sys.exit(1)

    # Decide protocols
    if args.proto == 'both':
        protocols = ['tcp', 'udp']
    elif args.proto in ('tcp', 'udp'):
        protocols = [args.proto]
    else:
        print(f"\n{RD}Unknown protocol '{args.proto}'. Choose tcp|udp|both.{R}")
        sys.exit(1)

    os.makedirs(args.out, exist_ok=True)
    all_results = {}

    start_time = time.time()

    for topo_name in selected:
        entry = TOPOLOGY_REGISTRY[topo_name]
        for proto in protocols:
            key = f"{topo_name}-{proto.upper()}"
            results = benchmark_topology(topo_name, entry, args, proto)
            all_results[key] = results

    elapsed = time.time() - start_time
    print(f"\n  {DIM}Total benchmark time: {elapsed:.1f}s{R}")

    # Full analysis report
    full_report(all_results, output_dir=args.out)


if __name__ == '__main__':
    main()

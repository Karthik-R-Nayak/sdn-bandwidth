"""
iperf_engine.py
───────────────
Runs iperf3 bandwidth tests between host pairs inside a live Mininet network.
Returns structured results for analysis.
"""

import time
import json
import re
from itertools import combinations


# ── low-level iperf3 runner ──────────────────────────────────────────────────

def _run_iperf3(server_host, client_host, duration=5, protocol='tcp',
                parallel=1, reverse=False, port=5201):
    """
    Start iperf3 server on server_host, run client on client_host.
    Returns parsed JSON dict or None on failure.
    """
    # Kill any stale iperf3 on that port
    server_host.cmd(f'pkill -f "iperf3 -s" 2>/dev/null; sleep 0.2')

    # Start server in background
    server_host.cmd(f'iperf3 -s -p {port} -1 -D 2>/dev/null')
    time.sleep(0.5)

    # Build client command
    cmd = (f'iperf3 -c {server_host.IP()} -p {port} '
           f'-t {duration} -P {parallel} --omit 1 -J')
    if protocol == 'udp':
        cmd += ' -u -b 0'
    if reverse:
        cmd += ' -R'

    out = client_host.cmd(cmd)

    # Cleanup server
    server_host.cmd('pkill -f "iperf3 -s" 2>/dev/null')

    try:
        return json.loads(out)
    except (json.JSONDecodeError, TypeError):
        return None


def _extract_tcp(data):
    """Extract TCP metrics from iperf3 JSON."""
    try:
        end = data['end']
        bps = end['sum_received']['bits_per_second']
        retx = end['sum_sent'].get('retransmits', 0)
        return {
            'throughput_mbps': bps / 1e6,
            'retransmits'    : retx,
            'jitter_ms'      : 0.0,
            'lost_packets'   : 0,
            'total_packets'  : 0,
            'loss_pct'       : 0.0,
        }
    except Exception:
        return None


def _extract_udp(data):
    """Extract UDP metrics from iperf3 JSON."""
    try:
        end  = data['end']
        summ = end['sum']
        bps  = summ['bits_per_second']
        lost = summ.get('lost_packets', 0)
        pkts = summ.get('packets', 1)
        return {
            'throughput_mbps': bps / 1e6,
            'retransmits'    : 0,
            'jitter_ms'      : summ.get('jitter_ms', 0.0),
            'lost_packets'   : lost,
            'total_packets'  : pkts,
            'loss_pct'       : (lost / pkts * 100) if pkts > 0 else 0.0,
        }
    except Exception:
        return None


def _extract_intervals(data, protocol):
    """Return per-second throughput samples (Mbps)."""
    samples = []
    try:
        for iv in data.get('intervals', []):
            total = sum(s.get('bits_per_second', 0) for s in iv.get('streams', []))
            samples.append(total / 1e6)
    except Exception:
        pass
    return samples


# ── fallback: use Mininet's built-in iperf (iperf2) ─────────────────────────

def _run_iperf2_fallback(net, h1, h2, duration=5, protocol='tcp'):
    """
    Fallback to Mininet's net.iperf() which uses iperf2.
    Returns a simple metrics dict.
    """
    try:
        result = net.iperf([h1, h2],
                           l4Type=protocol.upper(),
                           seconds=duration)
        # result = [server_bw_str, client_bw_str]
        def parse_bw(s):
            if not s:
                return 0.0
            m = re.search(r'([\d.]+)\s*(G|M|K)?bits', str(s), re.I)
            if not m:
                return 0.0
            val = float(m.group(1))
            unit = (m.group(2) or '').upper()
            if unit == 'G':  val *= 1000
            elif unit == 'K': val /= 1000
            return val

        bw = parse_bw(result[0]) if result else 0.0
        return {
            'throughput_mbps': bw,
            'retransmits'    : 0,
            'jitter_ms'      : 0.0,
            'lost_packets'   : 0,
            'total_packets'  : 0,
            'loss_pct'       : 0.0,
        }
    except Exception:
        return None


# ── public API ────────────────────────────────────────────────────────────────

def run_pair_test(net, h1, h2, duration=5, protocol='tcp',
                  parallel=1, reverse=False, port=5201, use_iperf3=True):
    """
    Run a single iperf test between h1 (client) → h2 (server).
    Returns dict with metrics + per-second samples.
    """
    metrics   = None
    samples   = []
    raw_data  = None

    if use_iperf3:
        raw_data = _run_iperf3(h2, h1, duration, protocol, parallel, reverse, port)
        if raw_data:
            if protocol == 'tcp':
                metrics = _extract_tcp(raw_data)
            else:
                metrics = _extract_udp(raw_data)
            samples = _extract_intervals(raw_data, protocol)

    if metrics is None:
        # iperf3 failed or not available — fall back to iperf2
        metrics = _run_iperf2_fallback(net, h1, h2, duration, protocol)

    if metrics is None:
        metrics = {
            'throughput_mbps': 0.0,
            'retransmits'    : 0,
            'jitter_ms'      : 0.0,
            'lost_packets'   : 0,
            'total_packets'  : 0,
            'loss_pct'       : 0.0,
        }

    return {
        'src'      : h1.name,
        'dst'      : h2.name,
        'src_ip'   : h1.IP(),
        'dst_ip'   : h2.IP(),
        'protocol' : protocol,
        'parallel' : parallel,
        'duration' : duration,
        'samples'  : samples,
        **metrics,
    }


def run_all_pairs(net, duration=5, protocol='tcp', parallel=1,
                  max_pairs=6, port=5201, use_iperf3=True):
    """
    Run iperf tests for all (or up to max_pairs) unique host pairs in net.
    Returns list of result dicts.
    """
    hosts   = net.hosts
    pairs   = list(combinations(hosts, 2))[:max_pairs]
    results = []

    for i, (h1, h2) in enumerate(pairs):
        result = run_pair_test(net, h1, h2,
                               duration=duration,
                               protocol=protocol,
                               parallel=parallel,
                               port=port + i,
                               use_iperf3=use_iperf3)
        results.append(result)

    return results


def run_selected_pairs(net, pairs, duration=5, protocol='tcp',
                       parallel=1, port=5201, use_iperf3=True):
    """
    Run tests for explicitly specified (src_name, dst_name) pairs.
    pairs: list of (str, str) host name tuples
    """
    host_map = {h.name: h for h in net.hosts}
    results  = []

    for i, (src_name, dst_name) in enumerate(pairs):
        h1 = host_map.get(src_name)
        h2 = host_map.get(dst_name)
        if not h1 or not h2:
            continue
        result = run_pair_test(net, h1, h2,
                               duration=duration,
                               protocol=protocol,
                               parallel=parallel,
                               port=port + i,
                               use_iperf3=use_iperf3)
        results.append(result)

    return results

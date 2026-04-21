"""
analyser.py
───────────
Statistical analysis and rich terminal reporting of iperf results.
No external GUI — pure terminal output with ANSI colours, tables,
sparklines, and ASCII bar charts.
"""

import statistics
import os
import csv
from datetime import datetime
from prettytable import PrettyTable

# ── ANSI palette ─────────────────────────────────────────────────────────────
R   = "\033[0m"
B   = "\033[1m"
DIM = "\033[2m"
CY  = "\033[96m"
GR  = "\033[92m"
YL  = "\033[93m"
RD  = "\033[91m"
MG  = "\033[95m"
BL  = "\033[94m"

# ── formatting helpers ────────────────────────────────────────────────────────
def _bw_colour(mbps):
    if mbps >= 90:  return GR
    if mbps >= 50:  return YL
    if mbps >= 10:  return MG
    return RD

def fmt_bw(mbps):
    c = _bw_colour(mbps)
    if mbps >= 1000:
        return f"{c}{mbps/1000:.3f} Gbps{R}"
    return f"{c}{mbps:.2f} Mbps{R}"

def fmt_bw_plain(mbps):
    if mbps >= 1000:
        return f"{mbps/1000:.3f} Gbps"
    return f"{mbps:.2f} Mbps"

SPARK = "▁▂▃▄▅▆▇█"

def sparkline(samples):
    if not samples:
        return "no data"
    lo, hi = min(samples), max(samples)
    rng = hi - lo or 1
    return "".join(SPARK[int((s - lo) / rng * (len(SPARK) - 1))] for s in samples)

def hr(char="─", width=74, colour=DIM):
    print(f"{colour}{char * width}{R}")

def header(title):
    print()
    hr("═", colour=CY)
    print(f"{B}{CY}  {title}{R}")
    hr("═", colour=CY)

def subheader(title):
    print(f"\n{B}{BL}  ▶  {title}{R}")
    hr("─", 62)


# ── per-topology report ───────────────────────────────────────────────────────

def print_topology_results(topo_name, results):
    """Print detailed per-pair results for one topology."""
    subheader(f"Topology: {topo_name}")

    if not results:
        print(f"  {RD}No results recorded.{R}")
        return

    for r in results:
        proto = r['protocol'].upper()
        pair  = f"{r['src']}({r['src_ip']}) → {r['dst']}({r['dst_ip']})"
        print(f"\n  {B}{pair}{R}  [{proto} | {r['parallel']} stream(s)]")
        print(f"    Throughput : {fmt_bw(r['throughput_mbps'])}")

        if proto == 'TCP':
            rtx_c = RD if r['retransmits'] > 5 else GR
            print(f"    Retransmits: {rtx_c}{r['retransmits']}{R}")
        else:
            jit_c  = RD if r['jitter_ms'] > 1.0 else GR
            loss_c = RD if r['loss_pct'] > 1.0  else GR
            print(f"    Jitter     : {jit_c}{r['jitter_ms']:.3f} ms{R}")
            print(f"    Packet loss: {loss_c}{r['lost_packets']}/{r['total_packets']} "
                  f"({r['loss_pct']:.2f}%){R}")

        if r.get('samples'):
            spark = sparkline(r['samples'])
            lo  = min(r['samples'])
            hi  = max(r['samples'])
            print(f"    Timeline   : {CY}{spark}{R}  "
                  f"{DIM}min={lo:.1f} max={hi:.1f} Mbps{R}")


# ── comparison summary table ──────────────────────────────────────────────────

def print_comparison_table(all_results):
    """
    all_results: dict  topo_name → list[result_dict]
    Prints one aggregated row per topology.
    """
    header("Cross-Topology Comparison")

    rows = []
    for topo_name, results in all_results.items():
        bws = [r['throughput_mbps'] for r in results if r['throughput_mbps'] > 0]
        if not bws:
            continue
        avg_bw = statistics.mean(bws)
        max_bw = max(bws)
        min_bw = min(bws)
        total_retx = sum(r.get('retransmits', 0) for r in results)
        avg_jitter = statistics.mean(
            [r.get('jitter_ms', 0) for r in results]) if results else 0
        avg_loss = statistics.mean(
            [r.get('loss_pct', 0) for r in results]) if results else 0
        pairs = len(results)
        rows.append({
            'name'      : topo_name,
            'pairs'     : pairs,
            'avg_bw'    : avg_bw,
            'max_bw'    : max_bw,
            'min_bw'    : min_bw,
            'retx'      : total_retx,
            'jitter'    : avg_jitter,
            'loss_pct'  : avg_loss,
        })

    if not rows:
        print(f"  {RD}No data to compare.{R}")
        return rows

    t = PrettyTable()
    t.field_names = ["Topology", "Pairs", "Avg BW", "Max BW", "Min BW",
                     "Total Retx", "Avg Jitter(ms)", "Avg Loss%"]
    t.align = "l"
    t.align["Pairs"] = "r"

    for r in rows:
        t.add_row([
            r['name'],
            r['pairs'],
            fmt_bw_plain(r['avg_bw']),
            fmt_bw_plain(r['max_bw']),
            fmt_bw_plain(r['min_bw']),
            r['retx'],
            f"{r['jitter']:.3f}",
            f"{r['loss_pct']:.2f}%",
        ])
    print(t)
    return rows


# ── ASCII bar chart ───────────────────────────────────────────────────────────

def print_bar_chart(rows):
    """Horizontal bar chart of average throughput per topology."""
    subheader("Average Throughput  (each █ ≈ 5 Mbps)")
    if not rows:
        return
    max_bw = max(r['avg_bw'] for r in rows) or 1
    for r in rows:
        bw    = r['avg_bw']
        bars  = max(1, int(bw / max_bw * 40))
        label = r['name'][:30].ljust(32)
        c     = _bw_colour(bw)
        print(f"  {label} {c}{'█' * bars}{R}  {fmt_bw(bw)}")


# ── statistical deep-dive ─────────────────────────────────────────────────────

def print_statistics(all_results):
    """Print per-topology and global statistics."""
    header("Statistical Analysis")

    all_bws = []
    for topo_name, results in all_results.items():
        bws = [r['throughput_mbps'] for r in results if r['throughput_mbps'] > 0]
        if not bws:
            continue
        all_bws.extend(bws)
        subheader(f"  {topo_name}")
        print(f"    Samples   : {len(bws)}")
        print(f"    Mean BW   : {fmt_bw(statistics.mean(bws))}")
        print(f"    Median BW : {fmt_bw(statistics.median(bws))}")
        if len(bws) > 1:
            print(f"    Std Dev   : {fmt_bw(statistics.stdev(bws))}")
        print(f"    Min / Max : {fmt_bw(min(bws))} / {fmt_bw(max(bws))}")

    if all_bws:
        subheader("Global (all topologies combined)")
        print(f"    Total samples : {len(all_bws)}")
        print(f"    Global mean   : {fmt_bw(statistics.mean(all_bws))}")
        print(f"    Global median : {fmt_bw(statistics.median(all_bws))}")
        if len(all_bws) > 1:
            print(f"    Global std dev: {fmt_bw(statistics.stdev(all_bws))}")
        print(f"    Global range  : {fmt_bw(min(all_bws))} – {fmt_bw(max(all_bws))}")


# ── recommendations ───────────────────────────────────────────────────────────

def print_recommendations(rows, all_results):
    """Actionable recommendations based on test results."""
    header("Recommendations & Insights")

    if not rows:
        return

    best  = max(rows, key=lambda r: r['avg_bw'])
    worst = min(rows, key=lambda r: r['avg_bw'])

    print(f"  {GR}{B}Best topology :{R}  {best['name']}  "
          f"(avg {fmt_bw(best['avg_bw'])})")
    print(f"  {RD}{B}Worst topology:{R}  {worst['name']}  "
          f"(avg {fmt_bw(worst['avg_bw'])})\n")

    tips = []

    # Throughput tips
    if best['avg_bw'] >= 90:
        tips.append(f"{GR}✔{R}  Near-line-rate achieved — link bandwidth is well utilised.")
    elif best['avg_bw'] >= 50:
        tips.append(f"{YL}⚠{R}  Moderate throughput. Consider increasing link bw or reducing delay.")
    else:
        tips.append(f"{RD}✖{R}  Low throughput. Check link parameters and switch CPU load.")

    # Retransmit tips
    total_retx = sum(r['retx'] for r in rows)
    if total_retx == 0:
        tips.append(f"{GR}✔{R}  No TCP retransmissions — network is stable.")
    elif total_retx < 20:
        tips.append(f"{YL}⚠{R}  Minor TCP retransmits ({total_retx}). "
                    "Consider larger send/receive buffers.")
    else:
        tips.append(f"{RD}✖{R}  High TCP retransmits ({total_retx}). "
                    "Tune tcp_wmem/tcp_rmem or reduce traffic load.")

    # Jitter tips
    high_jitter = [r for r in rows if r['jitter'] > 1.0]
    if not high_jitter:
        tips.append(f"{GR}✔{R}  UDP jitter is low across all topologies — suitable for real-time apps.")
    else:
        names = ', '.join(r['name'] for r in high_jitter)
        tips.append(f"{RD}✖{R}  High jitter in: {names}. "
                    "Check queue discipline and link delay settings.")

    # Loss tips
    high_loss = [r for r in rows if r['loss_pct'] > 1.0]
    if not high_loss:
        tips.append(f"{GR}✔{R}  Packet loss within acceptable limits across all topologies.")
    else:
        names = ', '.join(r['name'] for r in high_loss)
        tips.append(f"{RD}✖{R}  Packet loss > 1% in: {names}. "
                    "Increase max_queue_size or reduce offered load.")

    # Topology-specific tips
    topo_names = [r['name'].lower() for r in rows]
    if any('mesh' in n for n in topo_names):
        mesh_row = next(r for r in rows if 'mesh' in r['name'].lower())
        tips.append(f"{BL}ℹ{R}  Mesh topology shows {fmt_bw(mesh_row['avg_bw'])} avg — "
                    "redundant paths can improve fault tolerance.")
    if any('tree' in n for n in topo_names):
        tips.append(f"{BL}ℹ{R}  Tree topology is ideal for hierarchical SDN controllers "
                    "(e.g. Ryu/ONOS with spanning-tree).")
    if any('ring' in n for n in topo_names):
        tips.append(f"{BL}ℹ{R}  Ring topology requires STP/loop prevention — "
                    "verify your SDN controller handles this.")

    for tip in tips:
        print(f"  {tip}")


# ── CSV export ────────────────────────────────────────────────────────────────

def save_csv(all_results, path):
    """Save all pair-level results to a CSV file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = ['topology', 'src', 'dst', 'src_ip', 'dst_ip', 'protocol',
              'parallel', 'duration', 'throughput_mbps', 'retransmits',
              'jitter_ms', 'lost_packets', 'total_packets', 'loss_pct']
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for topo_name, results in all_results.items():
            for r in results:
                row = {k: r.get(k, '') for k in fields}
                row['topology'] = topo_name
                w.writerow(row)
    return path


def save_summary_txt(all_results, rows, path):
    """Save human-readable summary report."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    lines.append(f"SDN Bandwidth Analysis Report\n")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append("=" * 74 + "\n\n")

    lines.append("TOPOLOGY SUMMARY\n")
    lines.append(f"{'Topology':<28} {'Pairs':>5} {'Avg BW':>14} "
                 f"{'Max BW':>14} {'Min BW':>14} {'Retx':>6}\n")
    lines.append("-" * 74 + "\n")
    for r in rows:
        lines.append(
            f"{r['name']:<28} {r['pairs']:>5} "
            f"{fmt_bw_plain(r['avg_bw']):>14} "
            f"{fmt_bw_plain(r['max_bw']):>14} "
            f"{fmt_bw_plain(r['min_bw']):>14} "
            f"{r['retx']:>6}\n"
        )

    lines.append("\n\nPER-PAIR RESULTS\n")
    for topo_name, results in all_results.items():
        lines.append(f"\n  [{topo_name}]\n")
        for r in results:
            lines.append(
                f"    {r['src']} → {r['dst']}  "
                f"{fmt_bw_plain(r['throughput_mbps'])}  "
                f"retx={r.get('retransmits',0)}  "
                f"jitter={r.get('jitter_ms',0):.3f}ms  "
                f"loss={r.get('loss_pct',0):.2f}%\n"
            )

    with open(path, 'w') as f:
        f.writelines(lines)
    return path


# ── master report ─────────────────────────────────────────────────────────────

def full_report(all_results, output_dir='.'):
    """
    Print the complete terminal report and save CSV + TXT files.
    all_results: dict  topo_name → list[result_dict]
    Returns (csv_path, txt_path).
    """
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Per-topology detail
    header("Per-Topology Detailed Results")
    for topo_name, results in all_results.items():
        print_topology_results(topo_name, results)

    # Summary table + bar chart
    rows = print_comparison_table(all_results)
    print_bar_chart(rows)

    # Statistics
    print_statistics(all_results)

    # Recommendations
    print_recommendations(rows, all_results)

    # Save files
    csv_path = os.path.join(output_dir, f'bw_results_{ts}.csv')
    txt_path = os.path.join(output_dir, f'bw_report_{ts}.txt')
    save_csv(all_results, csv_path)
    save_summary_txt(all_results, rows, txt_path)

    header("Output Files")
    print(f"  {GR}✔  CSV results :{R}  {B}{csv_path}{R}")
    print(f"  {GR}✔  TXT report  :{R}  {B}{txt_path}{R}")

    hr("═", colour=CY)
    total_pairs = sum(len(v) for v in all_results.values())
    print(f"{B}{GR}  Done — {len(all_results)} topologies, {total_pairs} pair tests.{R}")
    hr("═", colour=CY)
    print()

    return csv_path, txt_path

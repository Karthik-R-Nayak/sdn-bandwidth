# SDN Mininet Bandwidth Measurement & Analysis Suite

Measures and compares bandwidth across **5 SDN network topologies** using
`iperf3`, records throughput, and produces a full terminal analysis report.

---

## Project Structure

```
sdn_bw_project/
├── run_tests.py              ← Main runner  (needs sudo + Mininet)
├── quick_test.py             ← Loopback simulation (no root needed)
├── iperf_engine.py           ← iperf3 test engine
├── analyser.py               ← Statistics, tables, charts, reports
├── topologies/
│   ├── __init__.py
│   ├── linear_topo.py        ← h1-s1-s2-s3-h2 chain
│   ├── star_topo.py          ← all hosts to one core switch
│   ├── tree_topo.py          ← fat-tree (depth=2, fanout=2)
│   ├── mesh_topo.py          ← full mesh between all switches
│   └── ring_topo.py          ← switches in a closed ring
└── results/                  ← generated CSV + TXT reports
```

---

## Requirements

```bash
sudo apt install mininet iperf3
pip install prettytable --break-system-packages
```

---

## Quick Start

### 1 — Loopback simulation (no root, no OVS needed)
```bash
python3 quick_test.py
```
Runs all 6 topology configurations over loopback using iperf3.
Full analysis + reports in `./results/`.

### 2 — Real Mininet (requires root + Open vSwitch)
```bash
sudo python3 run_tests.py
```

---

## run_tests.py — Full Options

```
sudo python3 run_tests.py [OPTIONS]

--topo    linear|star|tree|mesh|ring|all   (default: all)
--proto   tcp|udp|both                     (default: tcp)
--dur     test duration in seconds         (default: 5)
--streams parallel iperf streams           (default: 1)
--bw      link bandwidth Mbps              (default: 100)
--delay   link delay e.g. 5ms             (default: 5ms)
--loss    link loss % e.g. 0               (default: 0)
--pairs   max host-pairs per topology      (default: 4)
--out     output directory                 (default: ./results)
--cli     drop into Mininet CLI after tests
```

### Examples

```bash
# Test only the tree topology with TCP
sudo python3 run_tests.py --topo tree --proto tcp

# Test all topologies with both TCP and UDP
sudo python3 run_tests.py --proto both

# High-bandwidth test with 4 parallel streams
sudo python3 run_tests.py --bw 1000 --streams 4 --dur 10

# Simulate lossy links (2% loss)
sudo python3 run_tests.py --loss 2 --delay 10ms

# Interactive: drop into Mininet CLI after tests
sudo python3 run_tests.py --topo star --cli
```

---

## Topologies

| Name    | Structure                              | Switches | Hosts |
|---------|----------------------------------------|----------|-------|
| linear  | h1-s1-s2-s3-h3 chain                  | 3        | 3     |
| star    | all hosts to central switch            | 1        | 4     |
| tree    | fat-tree, depth=2, fanout=2            | 3        | 4     |
| mesh    | every switch connected to every other  | 4        | 4     |
| ring    | switches form a closed loop            | 4        | 4     |

---

## Output

The tool prints to the terminal:
- **Per-pair results** — throughput, retransmits, jitter, packet loss, sparkline timeline
- **Cross-topology comparison table**
- **ASCII bar chart** of average throughput
- **Statistical analysis** — mean, median, std dev, min/max per topology
- **Recommendations** — actionable tips based on observed metrics

And saves to `./results/`:
- `bw_results_<timestamp>.csv` — all pair-level data
- `bw_report_<timestamp>.txt` — human-readable summary

---

## SDN Controller Notes

The default controller is Mininet's built-in `OVSController` (learning switch).
To use a custom controller (Ryu, POX, ONOS):

```python
# In run_tests.py, replace:
from mininet.node import OVSController
# With your controller, e.g.:
from mininet.node import RemoteController

net = Mininet(..., controller=RemoteController)
```

Start your external controller before running `run_tests.py`.

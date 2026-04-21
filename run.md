Step 1 — System Update
sudo apt-get update && sudo apt-get upgrade -y

Step 2 — Install Mininet
sudo apt-get install -y mininet

Step 3 — Install Open vSwitch
sudo apt-get install -y openvswitch-switch openvswitch-common
sudo service openvswitch-switch start

Step 4 — Install iperf3
sudo apt-get install -y iperf3

Step 5 — Install Python dependencies
sudo apt-get install -y python3 python3-pip
pip3 install prettytable --break-system-packages




Step 8 — Run the project
Quick test (no root needed):
   python3 quick_test.py
Full Mininet test (requires root):
    sudo python3 run_tests.py
With options:
    sudo python3 run_tests.py --topo tree --proto tcp
    sudo python3 run_tests.py --proto both --dur 10
    sudo python3 run_tests.py --topo all --bw 100 --delay 5ms
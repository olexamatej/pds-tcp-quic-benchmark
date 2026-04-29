#!/usr/bin/env python3
"""Mininet topology: client -- router -- server."""

from __future__ import annotations

import time

from mininet.cli import CLI  # type: ignore[import-not-found]
from mininet.link import TCLink  # type: ignore[import-not-found]
from mininet.log import setLogLevel  # type: ignore[import-not-found]
from mininet.net import Mininet  # type: ignore[import-not-found]


class TestTopology:
    """Single bottleneck topology used by all experiments."""

    def __init__(self) -> None:
        self.net = None
        self.scenarios = {
            # 3-5% loss, low latency, mild jitter
            "wifi": "delay 10ms 3ms loss 4% rate 50mbit",
            # 600ms RTT target (300ms each direction), high jitter
            "starlink": "delay 300ms 75ms loss 1% rate 100mbit",
            # Limited bandwidth + deep queue to expose bufferbloat
            "bufferbloat": "delay 20ms 5ms rate 10mbit limit 5000",
        }

    def create(self):
        """Create topology and static routes."""
        # This topology has only hosts and links (no switches), so no OpenFlow
        # controller process is required.
        self.net = Mininet(controller=None, link=TCLink)

        client = self.net.addHost("client", ip="10.67.1.2/24")
        server = self.net.addHost("server", ip="10.67.2.2/24")
        router = self.net.addHost("router", ip="10.67.1.1/24")

        self.net.addLink(
            client,
            router,
            intfName1="client-eth",
            intfName2="router-eth1",
            params1={"ip": "10.67.1.2/24"},
            params2={"ip": "10.67.1.1/24"},
        )
        self.net.addLink(
            router,
            server,
            intfName1="router-eth2",
            intfName2="server-eth",
            params1={"ip": "10.67.2.1/24"},
            params2={"ip": "10.67.2.2/24"},
        )

        self.net.start()

        router.cmd("sysctl -w net.ipv4.ip_forward=1")
        client.cmd("ip route replace default via 10.67.1.1")
        server.cmd("ip route replace default via 10.67.2.1")

        return client, server, router

    def _apply_netem(self, router, netem_args: str) -> None:
        for iface in ("router-eth1", "router-eth2"):
            router.cmd(f"tc qdisc replace dev {iface} root netem {netem_args}")

    def apply_scenario(self, router, scenario: str) -> None:
        """Apply one of the predefined scenario profiles."""
        if scenario not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario}")
        self._apply_netem(router, self.scenarios[scenario])
        print(f"Applied scenario: {scenario}")

    def inject_loss_burst(
        self, router, scenario: str, loss_duration: float = 0.5
    ) -> None:
        """Inject short total loss burst, then restore active scenario."""
        if scenario not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario}")

        for iface in ("router-eth1", "router-eth2"):
            router.cmd(f"tc qdisc replace dev {iface} root netem loss 100% limit 10")

        time.sleep(loss_duration)
        self._apply_netem(router, self.scenarios[scenario])

    def stop(self) -> None:
        if self.net:
            self.net.stop()


if __name__ == "__main__":
    setLogLevel("info")
    topology = TestTopology()
    try:
        _client, _server, _router = topology.create()
        topology.apply_scenario(_router, "wifi")
        CLI(topology.net)
    finally:
        topology.stop()

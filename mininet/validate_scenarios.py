#!/usr/bin/env python3
"""Validate tc profiles with idle ping and qdisc output."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from topology import TestTopology


def main() -> None:
    output_dir = Path("/app/results/validation")
    output_dir.mkdir(parents=True, exist_ok=True)

    topology = TestTopology()
    results = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scenarios": {},
    }

    try:
        client, _server, router = topology.create()
        for scenario, profile in topology.scenarios.items():
            topology.apply_scenario(router, scenario)
            ping_output = client.cmd("ping -c 10 -i 0.2 10.67.2.2")
            qdisc_output = router.cmd("tc -s qdisc show")
            client_qdisc = client.cmd("tc qdisc show dev client-eth")
            results["scenarios"][scenario] = {
                "qdisc_profile": profile,
                "ping_output": ping_output,
                "qdisc_output": qdisc_output,
                "client_qdisc": client_qdisc,
            }
            print(f"\n=== {scenario} ===")
            print(profile)
            print(ping_output)
    finally:
        topology.stop()

    output_path = output_dir / "scenario_validation.json"
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)
    print(f"Saved: {output_path}")


if __name__ == "__main__":
    main()

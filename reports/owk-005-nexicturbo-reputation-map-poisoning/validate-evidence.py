#!/usr/bin/env python3
"""Validate evidence snippets for the OWK-005 reputation mapping report."""

from __future__ import annotations

import sys
import urllib.request


COMMIT = "790841d0472b69df32f0ea725eb221a7250de9e7"
BASE = f"https://raw.githubusercontent.com/owocki-bot/ai-bounty-board/{COMMIT}"


CHECKS = [
    (
        "server.js",
        "claim route accepts agentId",
        "const { address, agentId } = req.body;",
    ),
    (
        "server.js",
        "claim route registers agent before bounty lookup",
        "reputation.registerAgent(address, Number(agentId));",
    ),
    (
        "server.js",
        "bounty lookup happens after registerAgent",
        "const bounty = await getBounty(req.params.id);",
    ),
    (
        "server.js",
        "completion posts reputation by claimed wallet",
        "reputation.postBountyReputation(",
    ),
    (
        "reputation.js",
        "registerAgent overwrites wallet mapping",
        "KNOWN_AGENTS[walletAddress.toLowerCase()] = agentId;",
    ),
]


def fetch_text(path: str) -> str:
    with urllib.request.urlopen(f"{BASE}/{path}", timeout=20) as response:
        return response.read().decode("utf-8")


def main() -> int:
    texts: dict[str, str] = {}
    failures: list[str] = []

    for path, label, snippet in CHECKS:
        if path not in texts:
            texts[path] = fetch_text(path)
        if snippet not in texts[path]:
            failures.append(f"{path}: missing snippet for {label}: {snippet!r}")

    server = texts.get("server.js") or fetch_text("server.js")
    register_pos = server.find("reputation.registerAgent(address, Number(agentId));")
    lookup_pos = server.find("const bounty = await getBounty(req.params.id);", register_pos)
    if register_pos == -1 or lookup_pos == -1 or register_pos > lookup_pos:
        failures.append("server.js: registerAgent does not appear before getBounty in the claim route")

    if failures:
        print("Evidence validation failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("All evidence snippets matched the pinned source commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""
agent-os-world-demo: Immutable WorldState with versioning, branching, and diffing.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

# ─── ANSI color helpers ───────────────────────────────────────────────────────

RESET  = "\033[0m"
GREEN  = "\033[32m"
BLUE   = "\033[34m"
YELLOW = "\033[33m"
WHITE  = "\033[97m"
BOLD   = "\033[1m"

def green(s: str) -> str:  return f"{GREEN}{s}{RESET}"
def blue(s: str) -> str:   return f"{BLUE}{s}{RESET}"
def yellow(s: str) -> str: return f"{YELLOW}{s}{RESET}"
def white(s: str) -> str:  return f"{WHITE}{s}{RESET}"
def bold(s: str) -> str:   return f"{BOLD}{s}{RESET}"


# ─── Data models ─────────────────────────────────────────────────────────────

class Version(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    parent_id: str | None = None
    description: str


class Event(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: str
    payload: dict[str, Any]
    version_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WorldState(BaseModel):
    version: Version
    facts: dict[str, Any]
    event_log: list[Event] = Field(default_factory=list)

    model_config = {"frozen": True}  # enforce immutability

    def apply(self, event: Event) -> "WorldState":
        """Apply an event to produce a new WorldState. Original is unchanged."""
        set_facts: dict[str, Any] = event.payload.get("set_facts", {})
        new_facts = {**self.facts, **set_facts}

        new_version = Version(
            parent_id=self.version.id,
            description=event.payload.get("description", event.type),
        )
        new_event = event.model_copy(update={"version_id": new_version.id})
        new_log = list(self.event_log) + [new_event]

        return self.model_copy(update={
            "version": new_version,
            "facts": new_facts,
            "event_log": new_log,
        })

    def branch(self, description: str) -> "WorldState":
        """Clone current state into a new branch version."""
        branch_version = Version(
            parent_id=self.version.id,
            description=description,
        )
        return self.model_copy(update={
            "version": branch_version,
            "facts": dict(self.facts),
            "event_log": list(self.event_log),
        })

    def diff(self, other: "WorldState") -> dict[str, tuple[Any, Any]]:
        """Return {key: (self_val, other_val)} for all differing facts."""
        all_keys = set(self.facts) | set(other.facts)
        result: dict[str, tuple[Any, Any]] = {}
        for key in sorted(all_keys):
            a = self.facts.get(key)
            b = other.facts.get(key)
            if a != b:
                result[key] = (a, b)
        return result


# ─── Version tree helpers ─────────────────────────────────────────────────────

def collect_versions(states: list[WorldState]) -> dict[str, Version]:
    """Collect all unique versions from a list of WorldStates."""
    versions: dict[str, Version] = {}
    for ws in states:
        for event in ws.event_log:
            pass  # events carry version_id but versions live on WorldState
        versions[ws.version.id] = ws.version
    return versions


def print_version_tree(versions: dict[str, Version]) -> None:
    """Print a parent→child indented version tree."""
    # Build children map
    children: dict[str | None, list[Version]] = {}
    for v in versions.values():
        children.setdefault(v.parent_id, []).append(v)

    def render(vid: str | None, indent: int) -> None:
        for v in children.get(vid, []):
            ts = v.timestamp.strftime("%H:%M:%S.%f")[:-3]
            prefix = "    " * indent + ("└── " if indent > 0 else "")
            line = f"{prefix}[{v.id[:8]}] {bold(v.description)}  ({ts})"
            print(white(line))
            render(v.id, indent + 1)

    print(white(bold("\n🌳 Version Tree")))
    print(white("─" * 60))
    render(None, 0)


def print_event_log_summary(label: str, ws: WorldState) -> None:
    print(white(f"\n  📋 {label} — event_log ({len(ws.event_log)} events):"))
    for e in ws.event_log:
        payload_summary = {k: v for k, v in e.payload.items() if k != "description"}
        ts = e.timestamp.strftime("%H:%M:%S")
        print(white(f"     [{ts}] type={e.type}  payload={payload_summary}"))


# ─── Demo ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":

    # 1. Initial WorldState
    init_version = Version(description="initial")
    world0 = WorldState(
        version=init_version,
        facts={"weather": "cloudy", "agent_pos": [0, 0], "energy": 100, "task": "explore"},
    )
    print(green(f"\n🌍 Created initial WorldState  [{world0.version.id[:8]}]"))
    print(green(f"   facts: {world0.facts}"))

    # 2a. action1 — move to [1,0], energy → 90
    ev1 = Event(
        type="agent.action",
        payload={
            "description": "action1: move [1,0]",
            "action": "move",
            "set_facts": {"agent_pos": [1, 0], "energy": 90},
        },
        version_id="",  # will be overwritten by apply()
    )
    world1 = world0.apply(ev1)
    print(green(f"\n🌍 After action1  [{world1.version.id[:8]}]"))
    print(green(f"   facts: {world1.facts}"))

    # 2b. action2 — move to [1,1], energy → 80
    ev2 = Event(
        type="agent.action",
        payload={
            "description": "action2: move [1,1]",
            "action": "move",
            "set_facts": {"agent_pos": [1, 1], "energy": 80},
        },
        version_id="",
    )
    world2 = world1.apply(ev2)
    print(green(f"\n🌍 After action2  [{world2.version.id[:8]}]"))
    print(green(f"   facts: {world2.facts}"))

    # 3. Branch from world2 — "if we had taken another path"
    branch_world2 = world2.branch("branch: what if another path?")
    print(blue(f"\n🔀 Branch created from action2 state  [{branch_world2.version.id[:8]}]"))
    print(blue(f"   parent → [{branch_world2.version.parent_id[:8] if branch_world2.version.parent_id else 'none'}]"))

    # 4. Main line: action3 — find crystal
    ev3 = Event(
        type="agent.action",
        payload={
            "description": "action3: found crystal",
            "action": "discover",
            "set_facts": {"found_item": "crystal", "energy": 75},
        },
        version_id="",
    )
    world3 = world2.apply(ev3)
    print(green(f"\n🌍 After action3 (main)  [{world3.version.id[:8]}]"))
    print(green(f"   facts: {world3.facts}"))

    # 5. Branch: action3b — move to [2,1], find gold
    ev3b = Event(
        type="agent.action",
        payload={
            "description": "action3b: found gold",
            "action": "discover",
            "set_facts": {"agent_pos": [2, 1], "found_item": "gold", "energy": 70},
        },
        version_id="",
    )
    world3b = branch_world2.apply(ev3b)
    print(blue(f"\n🔀 Branch action3b applied  [{world3b.version.id[:8]}]"))
    print(blue(f"   facts: {world3b.facts}"))

    # 6. Diff main line vs branch
    delta = world3.diff(world3b)
    print(yellow(f"\n📊 Diff — main (action3) vs branch (action3b):"))
    print(yellow(f"   {'Key':<15} {'Main':^25} {'Branch':^25}"))
    print(yellow(f"   {'─'*15} {'─'*25} {'─'*25}"))
    for key, (val_a, val_b) in delta.items():
        print(yellow(f"   {key:<15} {str(val_a):^25} {str(val_b):^25}"))

    # 7. Version tree
    all_states = [world0, world1, world2, world3, branch_world2, world3b]
    versions = {v.version.id: v.version for v in all_states}
    print_version_tree(versions)

    # 8. Event log summaries
    print(white(bold("\n📋 Event Log Summaries")))
    print(white("─" * 60))
    named_states = [
        ("world0 (initial)",       world0),
        ("world1 (action1)",       world1),
        ("world2 (action2)",       world2),
        ("world3 (main action3)",  world3),
        ("branch_world2",          branch_world2),
        ("world3b (branch action3b)", world3b),
    ]
    for label, ws in named_states:
        print_event_log_summary(label, ws)

    print()

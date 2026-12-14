"""Read-only AVA capability registry.

This module inventories existing capabilities without running user tools,
user channels, skills, or changing AVA configuration.
Python 3.8 compatible; standard library only.
"""
import json
import platform
import sys
from pathlib import Path

from .. import config
from ..cronlib import HOME


PLANNED = {
    "subagents": "planned",
    "mcp_runtime": "planned",
    "plugin_lifecycle": "planned",
    "browser_automation": "planned",
    "heartbeat": "planned",
    "voice": "planned",
    "safe_update_rollback": "planned",
}


def _configured(cfg, *path):
    value = cfg
    for key in path:
        if not isinstance(value, dict):
            return False
        value = value.get(key)
    return bool(value)


def _tools():
    """List built-in tools only; never refresh or load user tools."""
    from .. import tools
    rows = []
    for mod in getattr(tools, "BUILTIN", ()):
        rows.append({
            "name": str(getattr(mod, "NAME", "unknown")),
            "description": str(getattr(mod, "DESCRIPTION", "")),
            "status": "present",
            "source": "builtin",
        })
    return sorted(rows, key=lambda item: item["name"])


def _skills():
    """Read skill metadata; do not execute skill content."""
    try:
        from ..tools import skills
        rows = []
        for name in skills.names():
            try:
                info = skills.info(name)
                rows.append({
                    "name": str(name),
                    "description": str(info.get("description", "")),
                    "status": "present",
                })
            except Exception:
                rows.append({
                    "name": str(name),
                    "description": "",
                    "status": "unreadable",
                })
        return rows
    except Exception:
        return []


def _channels(cfg):
    """Report known channel configuration without importing adapters."""
    rows = []
    definitions = (
        ("telegram", ("telegram", "token")),
        ("discord", ("discord", "token")),
        ("whatsapp", ("whatsapp", "enabled")),
        ("gateway", ("channels",)),
    )
    for name, path in definitions:
        if name == "gateway":
            sections = cfg.get("channels") or {}
            enabled = any(
                isinstance(value, dict)
                and value.get("enabled")
                and value.get("owner_ids")
                for value in sections.values()
            ) if isinstance(sections, dict) else False
        else:
            enabled = _configured(cfg, *path)
        rows.append({
            "name": name,
            "status": "configured" if enabled else "not_configured",
        })
    return rows


def snapshot():
    """Return a JSON-safe inventory; performs no configuration writes."""
    cfg = config.load()
    tools = _tools()
    skills = _skills()

    return {
        "registry_version": "1.0",
        "agent": "AVA",
        "developer": "AlaminXLabs",
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "python": sys.version.split()[0],
            "termux": bool(
                "com.termux" in str(Path.home())
                or __import__("os").environ.get("PREFIX", "").endswith("/com.termux/files/usr")
            ),
        },
        "summary": {
            "builtin_tools": len(tools),
            "skills": len(skills),
        },
        "tools": tools,
        "skills": skills,
        "channels": _channels(cfg),
        "capabilities": {
            "agent_loop": "present",
            "planning": "present",
            "permissions": "present",
            "persistent_memory": "present",
            "web_research": "present",
            "shell_and_files": "present",
            "scheduler": "present",
            "github": "present",
            "subagents": PLANNED["subagents"],
            "mcp_runtime": PLANNED["mcp_runtime"],
            "plugin_lifecycle": PLANNED["plugin_lifecycle"],
            "browser_automation": PLANNED["browser_automation"],
            "heartbeat": PLANNED["heartbeat"],
            "voice": PLANNED["voice"],
            "safe_update_rollback": PLANNED["safe_update_rollback"],
        },
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Show AVA capability inventory")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    data = snapshot()

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    print("AVA Capability Registry v%s" % data["registry_version"])
    print("Platform: %s | Python: %s | Termux: %s" % (
        data["platform"]["system"], data["platform"]["python"],
        "yes" if data["platform"]["termux"] else "no"))
    print("\nBuilt-in tools: %d" % data["summary"]["builtin_tools"])
    for item in data["tools"]:
        print("  [present] %s" % item["name"])
    print("\nSkills: %d" % data["summary"]["skills"])
    for item in data["skills"]:
        print("  [%s] %s" % (item["status"], item["name"]))
    print("\nChannels:")
    for item in data["channels"]:
        print("  [%s] %s" % (item["status"], item["name"]))
    print("\nCapabilities:")
    for name, status in data["capabilities"].items():
        print("  [%s] %s" % (status, name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

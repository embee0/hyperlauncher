"""Übersicht über alle Hyper-Gruppen, erzeugt aus den hyper_*.yaml.

Aufruf:
    uv run uebersicht.py      # alle Gruppen
    uv run uebersicht.py d    # nur Hyper+D

Raycast-Befehle werden mit ihrem echten Titel angezeigt: bei eigenen
Script-Commands aus der Kopfzeile des Skripts, bei Erweiterungen aus deren
package.json. So bleibt die Übersicht aktuell, wenn sich Titel ändern.
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from main import load_groups

SCRIPTS_DIR = Path.home() / "dev/raycast-scripts"
EXTENSIONS_DIR = Path.home() / ".config/raycast/extensions"


def script_title(slug: str) -> str | None:
    for path in SCRIPTS_DIR.glob(f"{slug}.*"):
        match = re.search(r"^# @raycast\.title (.+)$", path.read_text(errors="ignore"), re.MULTILINE)
        if match:
            return match.group(1).strip()
    return None


def extension_title(ext: str, command: str) -> str | None:
    for pkg in EXTENSIONS_DIR.glob("*/package.json"):
        try:
            data = json.loads(pkg.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("name") != ext:
            continue
        for cmd in data.get("commands", []):
            if cmd.get("name") == command:
                return f"{cmd.get('title', command)}  ({data.get('title', ext)})"
    return None


def describe(target) -> str:
    """Lesbare Beschreibung eines Eintrags."""
    if isinstance(target, dict):
        if "keys" in target:
            return target.get("name", target.get("app", "?"))
        app = target.get("app", "?")
        # Bundle-ID wie com.microsoft.Excel → Excel
        return app.rsplit(".", 1)[-1] if target.get("mode") == "b" else app
    if target.startswith("raycast://script-commands/"):
        slug = target.removeprefix("raycast://script-commands/")
        return script_title(slug) or f"{slug}  (Skript nicht gefunden!)"
    if target.startswith("raycast://extensions/"):
        parts = target.removeprefix("raycast://extensions/").split("/")
        if len(parts) == 3:
            return extension_title(parts[1], parts[2]) or f"{parts[2]}  (Erweiterung {parts[1]} nicht gefunden!)"
    if target.startswith(("http://", "https://")):
        url = urlparse(target)
        return f"{url.netloc}{url.path.rstrip('/')}  (Web)"
    return target


def render(groups: list[dict]) -> str:
    lines = []
    for g in groups:
        lines.append(f"Hyper+{g['leader'].upper()}   {g['title']}")
        width = max(len(seq) for seq in g["apps"])
        for seq in sorted(g["apps"]):
            text = describe(g["apps"][seq])
            if g["web_tabs"] and text.endswith("(Web)"):
                text = text.replace("(Web)", "(Web, wechselt zu offenem Tab)")
            lines.append(f"  {seq.upper():<{width}}  {text}")
        if g["raycast_only"]:
            lines.append("")
            lines.append("  Nur in Raycast (Alias):")
            for entry in g["raycast_only"]:
                alias = entry.get("alias", "")
                lines.append(f"  {alias:<4}  {describe(entry['command'])}")
        lines.append("")
    lines.append("Tipp: In Raycast den Bereich tippen (z. B. »download«, »hyper«),")
    lines.append("dann erscheinen alle Befehle dazu.")
    return "\n".join(lines)


def main():
    groups = load_groups()
    wanted = [a.lower() for a in sys.argv[1:]]
    if wanted:
        groups = [g for g in groups if g["leader"] in wanted]
        if not groups:
            raise SystemExit(f"Keine Gruppe für {', '.join(wanted)} gefunden.")
    print(render(groups))


if __name__ == "__main__":
    main()

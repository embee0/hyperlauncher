"""Erzeugt Karabiner-Regeln für Hyper+<Taste>-Gruppen aus YAML-Dateien.

Jede Datei hyper_<taste>.yaml in diesem Ordner beschreibt eine Gruppe:
Hyper+<taste> drücken, danach eine kurze Tastenfolge tippen.

Aufruf:
    uv run main.py            # Regeln erzeugen und in karabiner.json schreiben
    uv run main.py --dry-run  # nur zeigen, was sich ändern würde
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from shutil import copy2
from urllib.parse import quote

import yaml

HERE = Path(__file__).parent
KARABINER_PATH = Path.home() / ".config/karabiner/karabiner.json"
HYPER_MODIFIERS = ["right_control", "right_shift", "right_option", "right_command"]

# Deutsche Tastatur: Karabiner arbeitet mit US-Tastencodes, Y und Z sind vertauscht,
# Umlaute liegen auf den US-Tasten [ ; '.
DE_MAP = {"y": "z", "z": "y", "ü": "open_bracket", "ö": "semicolon", "ä": "quote"}

# Übersichtsfenster: in jeder Gruppe Hyper+<Starttaste>, dann Ü
OVERVIEW_KEY = "ü"
VIEWER = HERE / "viewer/hyper-uebersicht"
OVERVIEW_HTML = HERE / "build/uebersicht.html"

URL_PATTERN = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
WEB_PATTERN = re.compile(r"^https?://", re.IGNORECASE)

# Web-Adressen über die eigene Raycast-Erweiterung öffnen (~/dev/raycast-chrome-lesezeichen):
# ist die Seite schon in einem Chrome-Tab offen, wird dorthin gewechselt.
TAB_DEEPLINK = "raycast://extensions/micbr/chrome-lesezeichen/oeffnen?arguments="
UNSAFE_CHARS = set('"$`\\')


# ---------- Konfiguration laden und prüfen ----------

def load_groups() -> list[dict]:
    """Alle hyper_*.yaml laden. Fehlt `leader`, gilt die Taste aus dem Dateinamen."""
    groups = []
    for path in sorted(HERE.glob("hyper_*.yaml")):
        with open(path) as f:
            config = yaml.safe_load(f) or {}
        leader = str(config.get("leader", path.stem.removeprefix("hyper_"))).lower()
        groups.append({
            "file": path.name,
            "leader": leader,
            "title": config.get("title", f"Hyper+{leader} Launcher"),
            "apps": config.get("apps") or {},
            # nur für die Übersicht (uebersicht.py), erzeugt keine Karabiner-Regeln
            "raycast_only": config.get("raycast_only") or [],
            # web_tabs: true → http(s)-Ziele wechseln zu einem offenen Tab statt neu zu öffnen
            "web_tabs": bool(config.get("web_tabs", False)),
            # nur für die Übersicht: Anzeigename und Reihenfolge
            "label": config.get("label"),
            "order": config.get("order", 99),
        })
    if not groups:
        raise SystemExit("Keine hyper_*.yaml gefunden.")
    return groups


def validate_groups(groups: list[dict]) -> None:
    seen_leaders, seen_titles = {}, {}
    for g in groups:
        where = g["file"]
        if not re.fullmatch(r"[a-z]", g["leader"]):
            raise ValueError(f"{where}: leader muss ein einzelner Buchstabe a–z sein, nicht '{g['leader']}'.")
        if g["leader"] in seen_leaders:
            raise ValueError(f"{where}: Starttaste '{g['leader']}' ist schon in {seen_leaders[g['leader']]} belegt.")
        if g["title"] in seen_titles:
            raise ValueError(f"{where}: Titel '{g['title']}' ist schon in {seen_titles[g['title']]} vergeben.")
        seen_leaders[g["leader"]] = where
        seen_titles[g["title"]] = where
        if not g["apps"]:
            raise ValueError(f"{where}: keine Einträge unter apps.")
        validate_sequences(g["apps"], where)
        for seq, appinfo in g["apps"].items():
            app = appinfo if isinstance(appinfo, str) else appinfo.get("app", "")
            if not app or UNSAFE_CHARS & set(app):
                raise ValueError(f"{where}: '{seq}' hat ein leeres Ziel oder enthält \" $ ` \\ – nicht erlaubt.")
            if isinstance(appinfo, dict) and "keys" in appinfo:
                keys = appinfo["keys"]
                if not isinstance(keys, list) or not keys or not all(isinstance(k, dict) and "key_code" in k for k in keys):
                    raise ValueError(f"{where}: '{seq}': keys muss eine Liste von Tasten mit key_code sein.")


def validate_sequences(apps: dict, where: str) -> None:
    """Fehler werfen, wenn ein Kürzel ungültig oder Präfix eines längeren ist."""
    for seq in apps:
        if not re.fullmatch(r"[a-zäöü]+", str(seq)):
            raise ValueError(f"{where}: Kürzel '{seq}' darf nur aus Buchstaben a–z und äöü bestehen.")
        if seq == OVERVIEW_KEY:
            raise ValueError(f"{where}: '{OVERVIEW_KEY}' ist für die Übersicht reserviert.")
        for other in apps:
            if seq != other and other.startswith(seq):
                raise ValueError(f"{where}: '{seq}' ist Präfix von '{other}'. Bitte ändern.")


def check_foreign_hyper_keys(groups: list[dict], rules: list[dict], own_descriptions: set[str]) -> None:
    """Abbrechen, wenn eine Starttaste schon von einer fremden Hyper-Regel benutzt wird."""
    for rule in rules:
        if rule.get("description") in own_descriptions:
            continue
        for m in rule.get("manipulators", []):
            frm = m.get("from", {})
            mandatory = frm.get("modifiers", {}).get("mandatory", [])
            if not all(mod in mandatory for mod in HYPER_MODIFIERS):
                continue
            for g in groups:
                if frm.get("key_code") == DE_MAP.get(g["leader"], g["leader"]):
                    raise ValueError(
                        f"Hyper+{g['leader']} ist schon belegt durch die Regel "
                        f"„{rule.get('description', '(ohne Beschreibung)')}“."
                    )


# ---------- Manipulatoren erzeugen ----------

def make_actions(appinfo: dict | str, web_tabs: bool = False) -> tuple[list[tuple[list, list]], str]:
    """Was beim letzten Tastendruck passiert, und der Anzeigename.

    Rückgabe: Liste von Varianten (zusätzliche Bedingungen, to-Ereignisse).
    Normale Einträge haben eine Variante. Tastendruck-Einträge (`keys`) haben
    zwei: App ist schon vorne → Tasten sofort senden; sonst App nach vorn holen,
    kurz warten, dann senden.
    """
    if isinstance(appinfo, str):
        app = appinfo
        if web_tabs and WEB_PATTERN.match(app):
            # URL als JSON-Argument, vollständig prozentkodiert (keine Shell-Sonderzeichen)
            arg = quote(json.dumps({"url": app}), safe="")
            cmd = f'open "{TAB_DEEPLINK}{arg}"'
        elif URL_PATTERN.match(app):
            # Links aller Art (https://, raycast://, obsidian:// …) direkt öffnen
            cmd = f'open "{app}"'
        else:
            cmd = f'open -a "{app}"'
        return [([], [{"shell_command": cmd}])], app

    if appinfo.get("overview"):
        # Übersichtsfenster mit dieser Gruppe hervorgehoben
        return [([], [{"shell_command": f'"{VIEWER}" "{OVERVIEW_HTML}" {appinfo["overview"]}'}])], "Übersicht"

    app = appinfo["app"]
    if "keys" in appinfo:
        # Tastendruck in einer App, app = Bundle-ID
        keys = [dict(k) for k in appinfo["keys"]]
        delay = int(appinfo.get("delay_ms", 250))
        frontmost = {"type": "frontmost_application_if", "bundle_identifiers": [f"^{re.escape(app)}$"]}
        return [
            ([frontmost], keys),
            ([], [
                {"software_function": {"open_application": {"bundle_identifier": app}}},
                {"key_code": "vk_none", "hold_down_milliseconds": delay},
            ] + keys),
        ], appinfo.get("name", app)

    mode = appinfo.get("mode", "a")
    if mode not in ("a", "b"):
        raise ValueError(f"mode muss 'a' oder 'b' sein, nicht '{mode}'.")
    return [([], [{"shell_command": f'open -{mode} "{app}"'}])], app


def make_app_entries(leader: str, seq: str, appinfo: dict | str, web_tabs: bool = False) -> list[dict]:
    """Erzeuge Manipulatoren für eine Sequenz beliebiger Länge."""
    variants, app = make_actions(appinfo, web_tabs)
    active = f"hyper_{leader}_active"
    manipulators = []
    parts = list(seq)

    for i in range(len(parts)):
        prefix = "".join(parts[:i + 1])
        varname = f"hyper_{leader}_{prefix}_pressed"

        if i == 0:
            condition = {"type": "variable_if", "name": active, "value": 1}
        else:
            prev_prefix = "".join(parts[:i])
            condition = {"type": "variable_if", "name": f"hyper_{leader}_{prev_prefix}_pressed", "value": 1}

        from_key = DE_MAP.get(parts[i], parts[i])

        if i < len(parts) - 1:
            # Präfix-Schritt
            manipulators.append({
                "type": "basic",
                "conditions": [condition],
                "from": {
                    "key_code": from_key,
                    "modifiers": {"mandatory": [], "optional": ["any"]}
                },
                "to": [
                    {"set_variable": {"name": varname, "value": 1}},
                    {"set_variable": {"name": active, "value": 0}}
                ],
                "description": f"Hyper+{leader} {prefix} (prefix)"
            })
        else:
            # Letzter Schritt: App oder Link öffnen + alles zurücksetzen
            reset_vars = [
                {"set_variable": {"name": active, "value": 0}}
            ] + [
                {"set_variable": {"name": f"hyper_{leader}_{''.join(parts[:j])}_pressed", "value": 0}}
                for j in range(1, len(parts) + 1)
            ]
            for extra_conditions, events in variants:
                manipulators.append({
                    "type": "basic",
                    "conditions": [condition] + extra_conditions,
                    "from": {
                        "key_code": from_key,
                        "modifiers": {"mandatory": [], "optional": ["any"]}
                    },
                    "to": events + reset_vars,
                    "description": f"Hyper+{leader} {seq} → {app}"
                })

    return manipulators


def build_rule(group: dict) -> dict:
    leader, apps = group["leader"], group["apps"]
    active = f"hyper_{leader}_active"
    manipulators = []

    # Starter-Regel
    manipulators.append({
        "type": "basic",
        "from": {
            "key_code": DE_MAP.get(leader, leader),
            "modifiers": {
                "mandatory": list(HYPER_MODIFIERS),
                "optional": ["caps_lock"]
            }
        },
        "to": [{"set_variable": {"name": active, "value": 1}}],
        "description": f"Hyper+{leader} (start prefix)"
    })

    # Lange Sequenzen zuerst; Ü (Übersicht) gibt es in jeder Gruppe
    entries = dict(apps)
    entries[OVERVIEW_KEY] = {"overview": leader}
    for seq, appinfo in sorted(entries.items(), key=lambda x: -len(x[0])):
        manipulators.extend(make_app_entries(leader, seq, appinfo, group["web_tabs"]))

    # Falsche Taste: Zustand zurücksetzen
    manipulators.append({
        "type": "basic",
        "conditions": [{"type": "variable_if", "name": active, "value": 1}],
        "from": {"any": "key_code"},
        "to": [{"set_variable": {"name": active, "value": 0}}],
        "description": f"Reset Hyper+{leader} state on wrong key"
    })

    for seq in apps:
        for i in range(1, len(seq)):
            varname = f"hyper_{leader}_{seq[:i]}_pressed"
            manipulators.append({
                "type": "basic",
                "conditions": [{"type": "variable_if", "name": varname, "value": 1}],
                "from": {"any": "key_code"},
                "to": [
                    {"set_variable": {"name": varname, "value": 0}},
                    {"set_variable": {"name": active, "value": 0}}
                ],
                "description": f"Reset {varname} on wrong key"
            })

    return {"description": f"{group['title']} rules", "manipulators": manipulators}


# ---------- Karabiner-Konfiguration patchen ----------

def patch_karabiner_config(new_rules: list[dict], groups: list[dict], dry_run: bool) -> None:
    with open(KARABINER_PATH) as f:
        config = json.load(f)

    profile = next((p for p in config.get("profiles", []) if p.get("selected")), None)
    if profile is None:
        raise SystemExit("Kein aktives Karabiner-Profil gefunden.")
    rules = profile.setdefault("complex_modifications", {}).setdefault("rules", [])

    own = {r["description"] for r in new_rules}
    check_foreign_hyper_keys(groups, rules, own)

    changes = []
    for new in new_rules:
        idx = next((i for i, r in enumerate(rules) if r.get("description") == new["description"]), None)
        if idx is None:
            rules.append(new)
            changes.append(f"neu:       {new['description']} ({len(new['manipulators'])} Manipulatoren)")
        elif rules[idx] != new:
            rules[idx] = new
            changes.append(f"geändert:  {new['description']} ({len(new['manipulators'])} Manipulatoren)")
        else:
            changes.append(f"unverändert: {new['description']}")

    for line in changes:
        print("  " + line)

    if not any(not c.startswith("unverändert") for c in changes):
        print("✅ Nichts zu tun, karabiner.json bleibt, wie sie ist.")
        return
    if dry_run:
        print("🔎 Probelauf: nichts geschrieben.")
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = KARABINER_PATH.with_name(f"karabiner.json.bak-{stamp}")
    copy2(KARABINER_PATH, backup_path)
    print(f"📂 Backup: {backup_path}")

    tmp = KARABINER_PATH.with_suffix(".json.tmp")
    with open(tmp, "w") as f:
        json.dump(config, f, indent=2)
    os.replace(tmp, KARABINER_PATH)
    print(f"✅ Regeln in {KARABINER_PATH} eingetragen.")


# ---------- Main ----------

def main():
    dry_run = "--dry-run" in sys.argv[1:]
    groups = load_groups()
    try:
        validate_groups(groups)
        new_rules = [build_rule(g) for g in groups]
        patch_karabiner_config(new_rules, groups, dry_run)
    except ValueError as e:
        raise SystemExit(f"❌ {e}")
    if not dry_run:
        from uebersicht import write_html  # erst hier, uebersicht importiert main
        print(f"🗺️  Übersicht: {write_html(OVERVIEW_HTML)}")
        if not VIEWER.exists():
            print("⚠️  Übersichtsfenster noch nicht gebaut: viewer/build.sh ausführen.")


if __name__ == "__main__":
    main()

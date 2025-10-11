import yaml
import json
from pathlib import Path
from shutil import copy2


# ---------- Hilfsfunktionen ----------

def load_yaml_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def validate_sequences(apps: dict) -> None:
    """Fehler werfen, wenn ein kurzer Shortcut Präfix eines längeren ist."""
    for seq in apps:
        for other in apps:
            if seq != other and other.startswith(seq):
                raise ValueError(
                    f"Fehler in hyper_apps.yaml: '{seq}' ist Präfix von '{other}'. Bitte ändern."
                )


def make_app_entries(seq: str, appinfo: dict | str) -> list[dict]:
    """Erzeuge Manipulatoren für eine App-Sequenz beliebiger Länge."""

    # --- URL- und App-Erkennung ---
    if isinstance(appinfo, str):
        app = appinfo
        if app.startswith("http://") or app.startswith("https://"):
            cmd = f'open "{app}"'
        else:
            cmd = f'open -a "{app}"'
    else:
        app = appinfo["app"]
        mode = appinfo.get("mode", "a")
        cmd = f'open -{mode} "{app}"'

    manipulators = []
    parts = list(seq)

    for i in range(len(parts)):
        prefix = "".join(parts[:i+1])
        varname = f"hyper_o_{prefix}_pressed"

        if i == 0:
            condition = {"type": "variable_if", "name": "hyper_o_active", "value": 1}
        else:
            prev_prefix = "".join(parts[:i])
            condition = {"type": "variable_if", "name": f"hyper_o_{prev_prefix}_pressed", "value": 1}

        # --- Mapping für deutsche Tastatur: Y/Z vertauscht ---
        de_map = {"y": "z", "z": "y"}
        from_key = de_map.get(parts[i], parts[i])

        if i < len(parts) - 1:
            # Prefix-Schritt
            manipulators.append({
                "type": "basic",
                "conditions": [condition],
                "from": {
                    "key_code": from_key,
                    "modifiers": {"mandatory": [], "optional": ["any"]}
                },
                "to": [
                    {"set_variable": {"name": varname, "value": 1}},
                    {"set_variable": {"name": "hyper_o_active", "value": 0}}
                ],
                "description": f"Hyper+o {prefix} (prefix)"
            })
        else:
            # Letzter Schritt: App oder URL starten + Reset
            reset_vars = [
                {"set_variable": {"name": "hyper_o_active", "value": 0}}
            ] + [
                {"set_variable": {"name": f"hyper_o_{''.join(parts[:j])}_pressed", "value": 0}}
                for j in range(1, len(parts)+1)
            ]
            manipulators.append({
                "type": "basic",
                "conditions": [condition],
                "from": {
                    "key_code": from_key,
                    "modifiers": {"mandatory": [], "optional": ["any"]}
                },
                "to": [{"shell_command": cmd}] + reset_vars,
                "description": f"Hyper+o {seq} → {app}"
            })

    return manipulators


def build_all_manipulators(apps: dict, title: str) -> list[dict]:
    manipulators = []

    # Starter-Regel
    manipulators.append({
        "type": "basic",
        "from": {
            "key_code": "o",
            "modifiers": {
                "mandatory": ["right_control","right_shift","right_option","right_command"],
                "optional": ["caps_lock"]
            }
        },
        "to": [{"set_variable": {"name": "hyper_o_active", "value": 1}}],
        "description": "Hyper+o (start prefix)"
    })

    # Regeln für Apps, sortiert: lange Sequenzen zuerst
    for seq, appinfo in sorted(apps.items(), key=lambda x: -len(x[0])):
        manipulators.extend(make_app_entries(seq, appinfo))

    # Catch-Alls
    manipulators.append({
        "type": "basic",
        "conditions": [{"type": "variable_if", "name": "hyper_o_active", "value": 1}],
        "from": {"any": "key_code"},
        "to": [{"set_variable": {"name": "hyper_o_active", "value": 0}}],
        "description": "Reset Hyper+o state on wrong key"
    })

    for seq in apps:
        for i in range(1, len(seq)):
            prefix = seq[:i]
            varname = f"hyper_o_{prefix}_pressed"
            manipulators.append({
                "type": "basic",
                "conditions": [{"type": "variable_if", "name": varname, "value": 1}],
                "from": {"any": "key_code"},
                "to": [
                    {"set_variable": {"name": varname, "value": 0}},
                    {"set_variable": {"name": "hyper_o_active", "value": 0}}
                ],
                "description": f"Reset {varname} on wrong key"
            })

    return manipulators


def patch_karabiner_config(new_rule: dict, title: str) -> None:
    karabiner_path = Path.home() / ".config/karabiner/karabiner.json"

    # Backup
    backup_path = karabiner_path.with_suffix(".json.bak")
    copy2(karabiner_path, backup_path)
    print(f"📂 Backup erstellt: {backup_path}")

    with open(karabiner_path) as f:
        config = json.load(f)

    for profile in config.get("profiles", []):
        if profile.get("selected"):
            rules = profile.setdefault("complex_modifications", {}).setdefault("rules", [])
            rules = [r for r in rules if not r.get("description", "").startswith(title)]
            rules.append(new_rule)
            profile["complex_modifications"]["rules"] = rules
            break

    with open(karabiner_path, "w") as f:
        json.dump(config, f, indent=2)

    print(f"✅ Neue Regeln direkt in {karabiner_path} eingetragen.")


# ---------- Main ----------

def main():
    config_path = Path(__file__).parent / "hyper_apps.yaml"
    config = load_yaml_config(config_path)
    title = config.get("title", "Hyper+o Launcher")
    apps = config["apps"]

    validate_sequences(apps)

    manipulators = build_all_manipulators(apps, title)
    new_rule = {"description": f"{title} rules", "manipulators": manipulators}

    patch_karabiner_config(new_rule, title)


if __name__ == "__main__":
    main()
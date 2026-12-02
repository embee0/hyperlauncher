## Karabiner Hyper Launcher

Generate Karabiner-Elements rules for **Hyper+key groups**: press Hyper plus a leader key (e.g. `o`), then type a short sequence to open an app, a URL, or a Raycast command. Each group lives in its own YAML file; the script patches your active Karabiner profile and keeps a timestamped backup.

Current groups:

| File | Leader | Purpose |
|---|---|---|
| `hyper_o.yaml` | Hyper+`o` | **O**pen apps and websites |
| `hyper_d.yaml` | Hyper+`d` | Process the latest **D**ownload (Downloads Manager extension + own script commands from `~/dev/raycast-scripts`) |

### Run

```bash
uv run main.py --dry-run   # show what would change, write nothing
uv run main.py             # write the rules into karabiner.json
```

Or use the Raycast command **“Hyper: Tastenkürzel aktualisieren”** (`~/dev/raycast-scripts/update_karabiner_hyper_o_launcher.sh`). Karabiner picks up the change immediately.

### Group file format

```yaml
leader: d                    # single letter a–z; defaults to the letter in the file name
title: "Hyper+d Downloads"   # rule name in Karabiner; must stay stable (see below)
apps:
  m: "raycast://script-commands/download-hierher"   # any scheme:// is opened as a link
  f: "Finder"                                        # plain string = app name (open -a)
  e:
    app: "com.microsoft.Excel"
    mode: "b"                                        # b = bundle id, a = app name
```

- **Sequences** are one or more letters. Longer sequences are matched first; a sequence must not be a prefix of another in the same group (`m` and `mo` → error).
- **Raycast script commands:** `raycast://script-commands/<file name without extension>`. They run with Raycast’s permissions (e.g. access to `~/Downloads`, controlling Finder) and show their output as a HUD. The first deeplink call may ask for confirmation.
- **`web_tabs: true`** (group level): `http(s)` targets go through the own Raycast extension `~/dev/raycast-chrome-lesezeichen` (command `oeffnen`). If the page is already open in a Chrome tab, Chrome switches to it; otherwise it opens a new tab. Active in `hyper_o.yaml`.
- **German layout:** Y and Z are swapped automatically, for leaders too.

### Commands that live only in Raycast

Some commands belong to a group but get no Hyper key (e.g. to avoid a key conflict). List them under `raycast_only`; they produce no Karabiner rule and only show up in the overview. The alias is a reminder — set it in Raycast itself (find the command, ⌘K, “Add Alias”).

```yaml
raycast_only:
  - command: "raycast://script-commands/download-ins-vault"
    alias: "dv"
```

### Overview

```bash
uv run uebersicht.py      # all groups
uv run uebersicht.py d    # only Hyper+D
```

Raycast commands **“Hyper: Übersicht”** and **“Download: Übersicht”** show the same. Raycast entries are listed by their real title (read from the script header or the extension’s `package.json`), so the overview never goes stale; a missing script is flagged.

### Naming convention for Raycast commands

Own script commands are titled `Area: action` with `packageName` = area, e.g. `Download: hierher verschieben`, `Hyper: Tastenkürzel aktualisieren`, `mbqw: deploy`. Typing the area in Raycast lists all commands of that area — for `download` also those of the Downloads Manager extension. Aliases follow the Hyper letters: area letter + key (`dm`, `dv`).

### Hand-made Hyper rules (not generated)

Single-key Hyper shortcuts that are not launcher groups live directly in `karabiner.json`. The generator leaves them alone and refuses to use their keys as leaders.

| Key | Rule | Source |
|---|---|---|
| Hyper+W | delete last word (⌥⌫) | only in `karabiner.json` |
| Hyper+T | Chrome tab search: bring Chrome to front, then ⌘⇧A (250 ms pause if Chrome was not in front) | `handgemacht/hyper_t_chrome_tabsuche.json` |

To restore a hand-made rule, insert the JSON from `handgemacht/` into the active profile's `complex_modifications.rules`.

### Adding a new group

Create `hyper_<letter>.yaml`, run `--dry-run`, then run for real. Nothing else needs to change.

### Safety checks

The script aborts without writing if
- two files use the same leader or title,
- a leader is already used by another Hyper rule in your Karabiner config (e.g. Hyper+W),
- a sequence is a prefix of another, or contains anything but a–z,
- a target contains `"`, `$`, `` ` `` or `\` (they would break the shell command).

Each group gets its own Karabiner variables (`hyper_<leader>_active`, `hyper_<leader>_<prefix>_pressed`), so groups cannot interfere. A rule is identified by its exact description `"<title> rules"`: **changing a title creates a new rule** and leaves the old one behind (delete it in Karabiner). If nothing changed, `karabiner.json` is not touched.

### Reverting

Every write creates `~/.config/karabiner/karabiner.json.bak-YYYYMMDD-HHMMSS`. To roll back:

```bash
cp ~/.config/karabiner/karabiner.json.bak-<stamp> ~/.config/karabiner/karabiner.json
```

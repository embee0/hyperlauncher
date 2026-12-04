## Hyperlauncher

(`~/dev/hyperlauncher`, formerly `karabiner_hyper_o_launcher`.) Generate Karabiner-Elements rules for **Hyper+key groups**: press Hyper plus a leader key (e.g. `o`), then type a short sequence to open an app, a URL, or a Raycast command. Each group lives in its own YAML file; the script patches your active Karabiner profile and keeps a timestamped backup.

Current groups:

| File | Leader | Purpose |
|---|---|---|
| `hyper_o.yaml` | Hyper+`o` | **O**pen apps (programs only) |
| `hyper_u.yaml` | Hyper+`u` | Open websites (**U**RL); switches to an open Chrome tab if there is one |
| `hyper_b.yaml` | Hyper+`b` | **B**rowser: tab search, bookmarks (switch to open tab), history, incognito, copy tab as Markdown link, most visited sites |
| `hyper_d.yaml` | Hyper+`d` | Process the latest **D**ownload (Downloads Manager extension + own script commands from `~/dev/raycast-scripts`) |

### Run

```bash
uv run main.py --dry-run   # show what would change, write nothing
uv run main.py             # write the rules into karabiner.json
```

Or use the Raycast command **“Hyper: Tastenkürzel aktualisieren”** (`~/dev/raycast-scripts/update_hyperlauncher.sh`). Karabiner picks up the change immediately.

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
  t:                                                 # keystroke in an app
    name: "Tab-Suche (Chrome ⌘⇧A)"
    app: "com.google.Chrome"                         # bundle id
    keys:
      - key_code: "a"
        modifiers: ["left_command", "left_shift"]
    # delay_ms: 250                                  # optional, wait after bringing the app to front
```

- **Sequences** are one or more letters. Longer sequences are matched first; a sequence must not be a prefix of another in the same group (`m` and `mo` → error).
- **Raycast script commands:** `raycast://script-commands/<file name without extension>`. They run with Raycast’s permissions (e.g. access to `~/Downloads`, controlling Finder) and show their output as a HUD. The first deeplink call may ask for confirmation.
- **`web_tabs: true`** (group level): `http(s)` targets go through the own Raycast extension `~/dev/raycast-chrome-lesezeichen` (command `oeffnen`). If the page is already open in a Chrome tab, Chrome switches to it; otherwise it opens a new tab. Active in `hyper_u.yaml` (and `hyper_o.yaml`, as a fallback).
- **Rule of thumb:** programs → Hyper+O, websites → Hyper+U. Each group is its own namespace, so the same letter may mean different things in different groups. Start a new group when you hesitate which letter a new entry should get. Taken as leaders elsewhere: W (delete word), I/J/K/L (arrow keys); S avoided on purpose (too close to ⌘S).
- **Keystroke entries** (`app` + `keys`): if the app is already in front, the keys are sent at once; otherwise the app is brought to front, then after `delay_ms` (default 250) the keys are sent. Keys use Karabiner's `to` event format.
- **German layout:** Y and Z are swapped automatically, for leaders too.

### Commands that live only in Raycast

Some commands belong to a group but get no Hyper key (e.g. to avoid a key conflict). List them under `raycast_only`; they produce no Karabiner rule and only show up in the overview. The alias is a reminder — set it in Raycast itself (find the command, ⌘K, “Add Alias”).

```yaml
raycast_only:
  - command: "raycast://script-commands/download-ins-vault"
    alias: "dv"
```

### Overview window (Hyper+<group> Ü)

In **every group, Ü opens the overview**: a large borderless window with all Hyper keys, the current group highlighted. **Esc**, space, Q or a click outside closes it. Ü is reserved; the generator adds it to each group automatically.

- `main.py` writes `build/uebersicht.html` on every run (from all `hyper_*.yaml` plus `einzeltasten.yaml`), so the window opens instantly. Raycast titles are read from the script headers / extension `package.json`.
- The window is a tiny native app: `viewer/main.swift` (Cocoa + WebKit, no dependencies). Build once with `viewer/build.sh` (needs `swiftc` from the Command Line Tools). The binary `viewer/hyper-uebersicht` and `build/` are not in git.
- `einzeltasten.yaml`: Hyper keys that are not groups (arrow keys, delete word, Raycast hotkeys F/G/N), shown in their own card. Display only.
- Optional per group: `label` (card title) and `order` (position).
- Text version: `uv run uebersicht.py [leader]`. Raycast: “Hyper: Übersicht”, “Download: Übersicht” open the window too.
- Umlauts are allowed in sequences (`ä ö ü` → Karabiner `quote`, `semicolon`, `open_bracket`).

### Naming convention for Raycast commands

Own script commands are titled `Area: action` with `packageName` = area, e.g. `Download: hierher verschieben`, `Hyper: Tastenkürzel aktualisieren`, `mbqw: deploy`. Typing the area in Raycast lists all commands of that area — for `download` also those of the Downloads Manager extension. Aliases follow the Hyper letters: area letter + key (`dm`, `dv`).

### Hand-made Hyper rules (not generated)

Single-key Hyper shortcuts that are not launcher groups live directly in `karabiner.json`. The generator leaves them alone and refuses to use their keys as leaders.

| Key | Rule | Source |
|---|---|---|
| Hyper+W | delete last word (⌥⌫) | only in `karabiner.json` |

(Hyper+T existed briefly as a hand-made Chrome tab search; it moved to Hyper+B T on 2026-12-02 and is gone.)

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

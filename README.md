## Karabiner Hyper+O Launcher

Generate a complete Karabiner-Elements rule set that lets you launch apps or URLs by typing short sequences after pressing a Hyper+`o` prefix. The script reads your desired shortcuts from `hyper_apps.yaml`, patches your active Karabiner profile, and keeps a backup so you can roll back at any time.

### What you get
- Hyper+`o` becomes a lightweight launcher that accepts one- or multi-letter sequences.
- Each shortcut can open an app by name, by bundle identifier, or launch a URL.
- Built-in safety: sequence prefixes are validated so two entries never collide, and every write creates `~/.config/karabiner/karabiner.json.bak`.
- Works with German keyboard layouts—the script automatically swaps Y/Z when building the rules.

### Prerequisites
- macOS with [Karabiner-Elements](https://karabiner-elements.pqrs.org/) already configured.
- A Hyper key mapped to the right modifier cluster (`right_control` + `right_shift` + `right_option` + `right_command`). Caps Lock mapped to Hyper works well.
- Python 3.11+ (the project ships a `pyproject.toml`; any recent Python with `pip` is fine).

### Install & run
```bash
git clone https://github.com/<your-account>/karabiner_hyper_o_launcher.git
cd karabiner_hyper_o_launcher
python -m venv .venv && source .venv/bin/activate  # optional but recommended
pip install -e .
hyper-o-launcher  # or: python main.py
```

Running the command reads `hyper_apps.yaml`, generates a `Hyper+o Launcher` rule (default title), and writes it into the selected Karabiner profile. A backup file `karabiner.json.bak` is created beside your original config.

### Configure shortcuts
All customization lives in `hyper_apps.yaml`:

- `title`: Shown in Karabiner’s rule list. Use any string to group these manipulators.
- `apps`: Map each sequence to an action.
  - **Simple string**: treated as an app name (`open -a`) unless it starts with `http://` or `https://`, in which case it is opened in the default browser.
  - **Mapping `{app, mode}`**: lets you call `open -<mode> "<app>"`. Use mode `a` for app names (default) or `b` for bundle identifiers such as `com.microsoft.Excel`.

Example:
```yaml
title: "Hyper+o Launcher"
apps:
  f: "Finder"
  ki: "ChatGPT"
  e:
    app: "com.microsoft.Excel"
    mode: "b"
  yt: "https://www.youtube.com"
```

Rules are generated longest-first, so multi-letter sequences like `ki` or `yt` take precedence over single-letter shortcuts. If you accidentally reuse a prefix (e.g., `k` and `ki`), the script aborts with a clear error so you can fix the conflict.

### Using the launcher
1. Hold your Hyper key and tap `o`. This primes the Karabiner variable `hyper_o_active`.
2. Type the configured sequence (e.g., `f`, `ki`, `yt`). Each wrong key automatically resets the state so you can try again.

Because the generated manipulators reset their variables after every match, you do not need to press Escape or similar to exit the launcher state.

### Reverting changes
If you want to undo the generated rules, restore the backup:
```bash
cp ~/.config/karabiner/karabiner.json.bak ~/.config/karabiner/karabiner.json
```
Alternatively, open Karabiner-Elements, select your profile, and remove the rule whose description starts with the title you configured.

### Tips
- Re-run `hyper-o-launcher` whenever you edit `hyper_apps.yaml`—the script overwrites the prior rule with the new configuration.
- You can trigger URLs for web apps or shortcuts to Raycast commands by pointing them at `raycast://` URLs.
- Commit both `hyper_apps.yaml` and `karabiner.json.bak` to version control if you want to share the exact setup with teammates.

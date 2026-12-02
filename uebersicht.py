"""Übersicht über alle Hyper-Tasten, erzeugt aus den hyper_*.yaml und einzeltasten.yaml.

Aufruf:
    uv run uebersicht.py                 # alle Gruppen als Text
    uv run uebersicht.py d               # nur Hyper+D als Text
    uv run uebersicht.py --html DATEI    # als HTML-Seite für das Übersichtsfenster

Die HTML-Seite schreibt main.py bei jedem Lauf nach build/uebersicht.html.
Angezeigt wird sie vom kleinen Fenster in viewer/ (Hyper+<Gruppe> Ü, Esc schließt).

Raycast-Befehle erscheinen mit ihrem echten Titel: bei eigenen Script-Commands
aus der Kopfzeile des Skripts, bei Erweiterungen aus deren package.json.
"""

import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

from main import load_groups

HERE = Path(__file__).parent
SCRIPTS_DIR = Path.home() / "dev/raycast-scripts"
EXTENSIONS_DIR = Path.home() / ".config/raycast/extensions"
HTML_PATH = HERE / "build/uebersicht.html"


# ---------- Beschreibungen ----------

def script_title(slug: str) -> str | None:
    for path in SCRIPTS_DIR.glob(f"{slug}.*"):
        match = re.search(r"^# @raycast\.title (.+)$", path.read_text(errors="ignore"), re.MULTILINE)
        if match:
            return match.group(1).strip()
    return None


def extension_title(ext: str, command: str) -> tuple[str, str] | None:
    for pkg in EXTENSIONS_DIR.glob("*/package.json"):
        try:
            data = json.loads(pkg.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("name") != ext:
            continue
        for cmd in data.get("commands", []):
            if cmd.get("name") == command:
                return cmd.get("title", command), data.get("title", ext)
    return None


def describe_parts(target) -> tuple[str, str, str]:
    """(Text, Zusatz, Art) eines Eintrags. Art: App, Web, Raycast, Taste."""
    if isinstance(target, dict):
        if "keys" in target:
            return target.get("name", target.get("app", "?")), "", "Taste"
        app = target.get("app", "?")
        # Bundle-ID wie com.microsoft.Excel → Excel
        return (app.rsplit(".", 1)[-1] if target.get("mode") == "b" else app), "", "App"
    if target.startswith("raycast://script-commands/"):
        slug = target.removeprefix("raycast://script-commands/")
        title = script_title(slug)
        return (title, "", "Raycast") if title else (slug, "Skript nicht gefunden!", "Raycast")
    if target.startswith("raycast://extensions/"):
        parts = target.removeprefix("raycast://extensions/").split("/")
        if len(parts) == 3:
            found = extension_title(parts[1], parts[2])
            return (found[0], found[1], "Raycast") if found else (parts[2], f"Erweiterung {parts[1]} nicht gefunden!", "Raycast")
    if target.startswith(("http://", "https://")):
        url = urlparse(target)
        return f"{url.netloc.removeprefix('www.')}{url.path.rstrip('/')}", "", "Web"
    return target, "", "App"


def describe(target) -> str:
    text, extra, kind = describe_parts(target)
    return f"{text}  ({extra})" if extra else (f"{text}  (Web)" if kind == "Web" else text)


def load_einzeltasten() -> list[dict]:
    path = HERE / "einzeltasten.yaml"
    if not path.exists():
        return []
    return (yaml.safe_load(path.read_text()) or {}).get("einzeltasten", [])


def sorted_groups(groups: list[dict]) -> list[dict]:
    return sorted(groups, key=lambda g: (g.get("order", 99), g["leader"]))


def label_of(g: dict) -> str:
    return g.get("label") or re.sub(r"^Hyper\+\w\s*", "", g["title"])


# ---------- Text ----------

def render(groups: list[dict]) -> str:
    lines = []
    for g in sorted_groups(groups):
        lines.append(f"Hyper+{g['leader'].upper()}   {label_of(g)}")
        width = max(len(seq) for seq in g["apps"])
        for seq in sorted(g["apps"]):
            text = describe(g["apps"][seq])
            if g["web_tabs"] and text.endswith("(Web)"):
                text = text.replace("(Web)", "(Web, wechselt zu offenem Tab)")
            lines.append(f"  {seq.upper():<{width}}  {text}")
        lines.append(f"  {'Ü':<{width}}  diese Übersicht")
        if g["raycast_only"]:
            lines.append("")
            lines.append("  Nur in Raycast (Alias):")
            for entry in g["raycast_only"]:
                lines.append(f"  {entry.get('alias', ''):<4}  {describe(entry['command'])}")
        lines.append("")
    for e in load_einzeltasten():
        lines.append(f"Hyper+{e['keys']}   {e['text']}" + (f"  ({e['quelle']})" if e.get("quelle") else ""))
    return "\n".join(lines)


# ---------- HTML ----------

def kbds(seq: str) -> str:
    return "".join(f"<kbd>{html.escape(ch.upper())}</kbd>" for ch in seq)


def row(keys_html: str, text: str, extra: str, kind: str, hint: str = "") -> str:
    e = html.escape
    extra_html = f'<span class="extra">{e(extra)}</span>' if extra else ""
    hint_attr = f' title="{e(hint)}"' if hint else ""
    return (f'<div class="row"{hint_attr}><span class="keys">{keys_html}</span>'
            f'<span class="what">{e(text)}{extra_html}</span><span class="tag tag-{kind.lower()}">{e(kind)}</span></div>')


def strip_area(text: str, label: str) -> str:
    """'Browser: Lesezeichen suchen' in der Gruppe Browser → 'Lesezeichen suchen'."""
    m = re.match(r"^([^:]{2,20}):\s+(.+)$", text)
    if m and m.group(1).lower().rstrip("s") == label.lower().rstrip("s"):
        return m.group(2)
    return text


def render_html(groups: list[dict]) -> str:
    e = html.escape
    cards = []
    for g in sorted_groups(groups):
        rows = []
        for seq in sorted(g["apps"]):
            text, extra, kind = describe_parts(g["apps"][seq])
            text = strip_area(text, label_of(g))
            hint = "wechselt zu einem offenen Tab, sonst neu" if kind == "Web" and g["web_tabs"] else ""
            rows.append(row(kbds(seq), text, extra, kind, hint))
        if g["raycast_only"]:
            rows.append('<div class="sub">Nur in Raycast, per Alias</div>')
            for entry in g["raycast_only"]:
                text, extra, kind = describe_parts(entry["command"])
                text = strip_area(text, label_of(g))
                rows.append(row(f'<code>{e(entry.get("alias", ""))}</code>', text, extra, kind))
        cards.append(
            f'<section class="card" data-leader="{e(g["leader"])}">'
            f'<h2><span class="lead"><kbd class="hyper">Hyper</kbd><kbd class="big">{e(g["leader"].upper())}</kbd></span>'
            f'<span class="label">{e(label_of(g))}</span></h2>{"".join(rows)}</section>'
        )

    singles = load_einzeltasten()
    if singles:
        rows = [row(kbds(s["keys"].replace(" ", "")) if len(s["keys"]) < 6 else f'<code>{e(s["keys"])}</code>',
                    s["text"], "" if s.get("quelle") in (s.get("art"), "Karabiner") else s.get("quelle", ""), s.get("art", "Taste")) for s in singles]
        cards.append(f'<section class="card" data-leader="_"><h2><span class="lead"><kbd class="hyper">Hyper</kbd></span>'
                     f'<span class="label">Einzeltasten</span></h2>{"".join(rows)}</section>')

    return HTML_TEMPLATE.replace("{{CARDS}}", "\n".join(cards))


HTML_TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="color-scheme" content="light dark">
<title>Hyper-Übersicht</title>
<style>
  :root {
    --text: #1d1d1f; --muted: #6e6e73; --card: rgba(255,255,255,.62); --line: rgba(0,0,0,.08);
    --kbd-bg: #fff; --kbd-line: rgba(0,0,0,.16); --accent: #1f5e68; --accent-soft: rgba(31,94,104,.12);
    --tag-app: #5b5b60; --tag-web: #1f5e68; --tag-raycast: #8a4b2d; --tag-taste: #4b4b8a;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --text: #f2f2f4; --muted: #a1a1a8; --card: rgba(40,40,44,.62); --line: rgba(255,255,255,.08);
      --kbd-bg: #3a3a3f; --kbd-line: rgba(255,255,255,.14); --accent: #6fb7c2; --accent-soft: rgba(111,183,194,.14);
      --tag-app: #b0b0b6; --tag-web: #6fb7c2; --tag-raycast: #e0a07c; --tag-taste: #a9a9f0;
    }
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; background: transparent; color: var(--text);
    font: 14px/1.35 -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; -webkit-font-smoothing: antialiased; }
  body { padding: 26px 30px 18px; height: 100vh; display: flex; flex-direction: column; }
  header { display: flex; align-items: baseline; gap: 14px; margin-bottom: 18px; }
  header h1 { font: 600 22px/1 -apple-system, "SF Pro Display", sans-serif; margin: 0; letter-spacing: -.01em; }
  header .hint { color: var(--muted); font-size: 13px; }
  header .esc { margin-left: auto; color: var(--muted); font-size: 12px; }
  main { columns: 4 290px; column-gap: 18px; flex: 1; }
  .card { display: inline-block; width: 100%; break-inside: avoid; background: var(--card); border: 1px solid var(--line); border-radius: 14px;
    padding: 12px 14px 10px; margin: 0 0 18px; transition: box-shadow .2s, border-color .2s; }
  .card.current { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
  h2 { display: flex; align-items: center; gap: 10px; margin: 0 0 8px; font: 600 15px/1.2 -apple-system, sans-serif; }
  .lead { display: inline-flex; gap: 4px; }
  .label { color: var(--text); }
  .row { display: grid; grid-template-columns: 58px 1fr auto; align-items: center; gap: 8px;
    padding: 4px 0; border-top: 1px solid var(--line); }
  .row:first-of-type { border-top: 0; }
  .keys { display: inline-flex; gap: 3px; }
  kbd { display: inline-block; min-width: 20px; padding: 1px 5px; text-align: center; border-radius: 5px;
    background: var(--kbd-bg); border: 1px solid var(--kbd-line); border-bottom-width: 2px;
    font: 600 12px/18px "SF Mono", ui-monospace, monospace; color: var(--text); }
  kbd.hyper { font: 500 11px/18px -apple-system, sans-serif; color: var(--muted); }
  kbd.big { background: var(--accent); color: #fff; border-color: var(--accent); }
  code { font: 12px "SF Mono", ui-monospace, monospace; color: var(--accent); }
  .what { overflow-wrap: anywhere; }
  .extra { display: block; color: var(--muted); font-size: 11.5px; line-height: 1.2; }
  .tag { font-size: 10.5px; letter-spacing: .02em; text-transform: uppercase; opacity: .85; }
  .tag-app { color: var(--tag-app); } .tag-web { color: var(--tag-web); }
  .tag-raycast { color: var(--tag-raycast); } .tag-taste { color: var(--tag-taste); }
  .sub { margin: 8px 0 2px; font-size: 11.5px; color: var(--muted); }
  footer { color: var(--muted); font-size: 12px; padding-top: 4px; }
</style>
</head>
<body>
<header>
  <h1>Hyper-Tasten</h1>
  <span class="hint">Hyper + Gruppe, dann Buchstabe · Ü in jeder Gruppe öffnet diese Übersicht</span>
  <span class="esc"><kbd>esc</kbd> schließt</span>
</header>
<main>
{{CARDS}}
</main>
<footer>In Raycast den Bereich tippen (»download«, »browser«, »hyper«), dann erscheinen alle Befehle dazu.</footer>
<script>
  function highlight(leader) {
    const card = document.querySelector('.card[data-leader="' + leader + '"]');
    if (card) card.classList.add("current");
  }
  const fromHash = location.hash.slice(1);
  if (fromHash) highlight(fromHash);
</script>
</body>
</html>
"""


def write_html(path: Path = HTML_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(load_groups()), encoding="utf-8")
    return path


# ---------- Main ----------

def main():
    args = sys.argv[1:]
    if args[:1] == ["--html"]:
        out = write_html(Path(args[1]) if len(args) > 1 else HTML_PATH)
        print(out)
        return
    groups = load_groups()
    wanted = [a.lower() for a in args]
    if wanted:
        groups = [g for g in groups if g["leader"] in wanted]
        if not groups:
            raise SystemExit(f"Keine Gruppe für {', '.join(wanted)} gefunden.")
    print(render(groups))


if __name__ == "__main__":
    main()

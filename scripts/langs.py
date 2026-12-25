#!/usr/bin/env python3
"""Langages que j'écris moi-même, mesurés dans mes dépôts publics.

Compte les lignes ajoutées par mes commits (identités dans AUTHORS),
hors commits de fusion et hors code écrit avec un agent (voir AI_PATTERN
et AGENT_REPOS). Produit deux cartes SVG, activité et langages, plus un
récapitulatif langs.json.

Usage : python3 scripts/langs.py <dossier de sortie>
"""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

USER = "untypequicode"
AUTHORS = {"untypequicode", "ethan facca"}  # noms d'auteur git (casse ignorée)
AUTHOR_IDS = {"106162530+untypequicode@users.noreply.github.com"}

# Dépôts publics d'organisations où j'ai écrit du code.
EXTRA_REPOS = [
    "Les-4-fantastiques/ekoroji",
    "les-codeurs-lunaires/green-growth",
    "les-optimciens-du-web/divequest",
    "Bubble-Sorters/bublo",
    "Universite-de-Bordeaux/maze",
    "Iuris-tech/LumiWood",
]
SKIP_REPOS = {f"{USER}/{USER}"}

# Un commit est exclu s'il porte la signature de Claude Code, ainsi que tous les commits
# suivants du même dépôt : une fois l'agent arrivé, il n'est plus toujours cité.
AI_PATTERN = re.compile(r"co-authored-by:.*(claude|anthropic)|generated with \[?claude|noreply@anthropic\.com", re.I)
# Dépôts écrits avec une IA dès le départ, même sans signature dans les commits : exclus en entier.
AGENT_REPOS = {f"{USER}/looty", f"{USER}/nixos-flakes", f"{USER}/celcat-ics", f"{USER}/swiss-curriculum-vitae"}

# Au-delà, un fichier ajouté d'un coup est jugé copié ou généré.
MAX_LINES_PER_FILE_COMMIT = 2000

EXTENSIONS = {
    ".rs": "Rust", ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++",
    ".hh": "C++", ".c": "C", ".h": "C/C++", ".py": "Python",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript",
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript",
    ".vue": "Vue", ".astro": "Astro", ".html": "HTML", ".css": "CSS",
    ".scss": "SCSS", ".nix": "Nix", ".sh": "Shell", ".bash": "Shell",
    ".mzn": "MiniZinc", ".tex": "TeX", ".sty": "TeX", ".cls": "TeX",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".swift": "Swift",
    ".cs": "C#", ".go": "Go", ".lua": "Lua", ".sql": "SQL",
}
IGNORED_PATH = re.compile(
    r"(^|/)(node_modules|vendor|third_party|dist|build|target|\.nuxt|\.output|"
    r"Plugins|Intermediate|Binaries)/|\.min\.(js|css)$|-lock\.|\.lock$"
)

# Direction artistique d'ethanfacca.fr : papier, encre, accent vert,
# Familjen Grotesk et JetBrains Mono (sous-ensembles embarqués, licence OFL).
PAPER, INK, ACCENT = "#f4f3ef", "#111111", "#087436"
FONTS = Path(__file__).parent / "fonts"


def api(path):
    req = urllib.request.Request(f"https://api.github.com{path}")
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def list_repos():
    repos = [
        r["full_name"]
        for r in api(f"/users/{USER}/repos?type=owner&per_page=100")
        if not r["fork"] and not r["private"]
    ]
    return [r for r in repos + EXTRA_REPOS if r not in SKIP_REPOS]


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True,
                          capture_output=True, text=True, errors="replace").stdout


def is_me(name, email):
    return name.strip().lower() in AUTHORS or email.strip().lower() in AUTHOR_IDS


def analyse(repo, workdir):
    path = Path(workdir) / repo.replace("/", "__")
    subprocess.run(["git", "clone", "--quiet", "--bare", "--single-branch",
                    f"https://github.com/{repo}.git", str(path)], check=True)

    # Commits retenus : les miens, écrits avant l'arrivée d'un agent.
    kept, excluded, agent_seen = set(), 0, repo in AGENT_REPOS
    raw = git("log", "--no-merges", "--reverse", "--date-order",
              "--format=%H%x1f%an%x1f%ae%x1f%B%x1e", cwd=path)
    for entry in raw.split("\x1e"):
        parts = entry.strip("\n").split("\x1f")
        if len(parts) < 4:
            continue
        agent_seen = agent_seen or bool(AI_PATTERN.search(parts[3]))
        if not is_me(parts[1], parts[2]):
            continue
        if agent_seen:
            excluded += 1
        else:
            kept.add(parts[0])

    langs, current = Counter(), None
    for line in git("log", "--no-merges", "--numstat", "--format=@%H", cwd=path).splitlines():
        if line.startswith("@"):
            current = line[1:]
            continue
        if current not in kept or not line.strip():
            continue
        added, _, file = line.split("\t", 2)
        if added == "-" or IGNORED_PATH.search(file):
            continue
        # Renommage : « a => b » ou « dossier/{a => b}.ext », on garde la cible.
        target = file.split(" => ")[-1].replace("}", "")
        lang = EXTENSIONS.get(Path(target).suffix.lower())
        if lang and int(added) <= MAX_LINES_PER_FILE_COMMIT:
            langs[lang] += int(added)

    # .h : C ou C++ selon le langage dominant du dépôt.
    if "C/C++" in langs:
        target = "C++" if langs["C++"] >= langs["C"] else "C"
        langs[target] += langs.pop("C/C++")
    return len(kept), excluded, langs


def font_face(family, file, weight):
    data = base64.b64encode((FONTS / file).read_bytes()).decode()
    return (f"@font-face {{ font-family: '{family}'; font-weight: {weight}; "
            f"src: url(data:font/woff2;base64,{data}) format('woff2'); }}")


def card(height, caption, aside, body, width=400):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(caption.capitalize())}">
<style>
  {font_face("Familjen Grotesk", "familjengrotesk.woff2", "400 700")}
  {font_face("JetBrains Mono", "jetbrainsmono.woff2", "400")}
  .sans {{ font-family: 'Familjen Grotesk', 'Helvetica Neue', Arial, sans-serif; fill: {INK}; }}
  .mono {{ font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: 11px; letter-spacing: 0.04em; fill: {INK}; fill-opacity: 0.65; }}
  .fort {{ font-weight: 700; letter-spacing: -0.04em; }}
  .filet {{ stroke: {INK}; stroke-opacity: 0.15; }}
</style>
<rect width="{width}" height="{height}" fill="{PAPER}"/>
<text x="20" y="28" class="mono">{escape(caption.upper())}</text>
<text x="{width - 20}" y="28" class="mono" text-anchor="end">{escape(aside.upper())}</text>
<line x1="20" y1="40.5" x2="{width - 20}" y2="40.5" stroke="{INK}"/>
{body}
</svg>
"""


def number(n):
    return f"{n:,}".replace(",", " ")


def stats_card(commits, lines, repos, height=250):
    rows = [("Commits", number(commits), INK),
            ("Lignes de code écrites", number(lines), ACCENT),
            ("Dépôts publics", str(repos), INK)]
    step = (height - 52) / len(rows)
    body = ""
    for i, (label, value, color) in enumerate(rows):
        top = 40 + i * step
        if i:
            body += f'<line x1="20" y1="{top + 0.5:.1f}" x2="380" y2="{top + 0.5:.1f}" class="filet"/>\n'
        base = top + step / 2 + 13
        body += (f'<text x="20" y="{base - 9:.1f}" class="mono">{escape(label.upper())}</text>\n'
                 f'<text x="380" y="{base:.1f}" class="sans fort" font-size="38" '
                 f'text-anchor="end" style="fill: {color}">{value}</text>\n')
    return card(height, "Activité", "Écrit par moi", body)


def langs_card(langs, top=7, height=250):
    total = sum(langs.values()) or 1
    items = langs.most_common(top)
    largest = items[0][1] if items else 1
    step = (height - 52) / top
    body = ""
    for i, (lang, n) in enumerate(items):
        y = 40 + i * step
        if i:
            body += f'<line x1="20" y1="{y + 0.5:.1f}" x2="380" y2="{y + 0.5:.1f}" class="filet"/>\n'
        mid = y + step / 2
        bar = 160 * n / largest
        body += (f'<text x="20" y="{mid + 5:.1f}" class="sans" font-size="15">{escape(lang)}</text>\n'
                 f'<rect x="150" y="{mid - 3:.1f}" width="{bar:.1f}" height="6" fill="{ACCENT if i == 0 else INK}"/>\n'
                 f'<text x="380" y="{mid + 4:.1f}" class="mono" text-anchor="end">{100 * n / total:.1f} %</text>\n')
    return card(height, "Langages", "Écrits par moi", body)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    out.mkdir(parents=True, exist_ok=True)
    total_langs, commits, excluded_total, details = Counter(), 0, 0, {}
    repos = list_repos()
    with tempfile.TemporaryDirectory() as tmp:
        for repo in repos:
            try:
                kept, excluded, langs = analyse(repo, tmp)
            except subprocess.CalledProcessError as e:
                print(f"! {repo} : {e}", file=sys.stderr)
                continue
            commits += kept
            excluded_total += excluded
            total_langs.update(langs)
            details[repo] = {"commits": kept, "commits_agent_exclus": excluded, "langages": dict(langs)}
            print(f"{repo:55} {kept:5} commits, {excluded:4} exclus (agent), {sum(langs.values()):7} lignes")

    lines = sum(total_langs.values())
    (out / "stats.svg").write_text(stats_card(commits, lines, len(details)))
    (out / "langs.svg").write_text(langs_card(total_langs))
    (out / "langs.json").write_text(json.dumps(
        {"commits": commits, "commits_agent_exclus": excluded_total, "lignes": lines,
         "langages": dict(total_langs.most_common()), "depots": details},
        ensure_ascii=False, indent=2))
    print(f"\nTotal : {commits} commits, {excluded_total} exclus, {lines} lignes")
    for lang, n in total_langs.most_common():
        print(f"  {lang:12} {100 * n / (lines or 1):5.1f} %  ({n})")


if __name__ == "__main__":
    main()

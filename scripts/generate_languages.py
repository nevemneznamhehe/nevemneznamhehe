import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USERNAME = "nevemneznamhehe"
ORGANIZATION = "lineage-panther"
API_URL = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN")

if not TOKEN:
    raise RuntimeError("GITHUB_TOKEN is required to fetch repository language data.")

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "profile-language-chart",
    "X-GitHub-Api-Version": "2022-11-28",
}


def get_json(path):
    request = urllib.request.Request(f"{API_URL}{path}", headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub API request failed ({error.code}) for {path}: {details}"
        ) from error


def list_repositories(path, query):
    repositories = []
    page = 1
    while True:
        parameters = {**query, "per_page": 100, "page": page}
        page_repositories = get_json(
            f"{path}?{urllib.parse.urlencode(parameters)}"
        )
        if not isinstance(page_repositories, list):
            raise RuntimeError(f"Expected a repository list from {path}.")
        repositories.extend(page_repositories)
        if len(page_repositories) < 100:
            return repositories
        page += 1


all_repositories = [
    *list_repositories(f"/users/{USERNAME}/repos", {"type": "owner"}),
    *list_repositories(f"/orgs/{ORGANIZATION}/repos", {"type": "public"}),
]
repositories = {
    repository["full_name"]: repository
    for repository in all_repositories
    if not repository.get("private") and not repository.get("archived")
}

language_bytes = {}
for repository in repositories.values():
    owner = urllib.parse.quote(repository["owner"]["login"], safe="")
    name = urllib.parse.quote(repository["name"], safe="")
    languages = get_json(f"/repos/{owner}/{name}/languages")
    for language, byte_count in languages.items():
        if isinstance(byte_count, bool) or not isinstance(byte_count, int) or byte_count < 0:
            raise RuntimeError(
                f"Invalid language byte count for {repository['full_name']}: {language}"
            )
        language_bytes[language] = language_bytes.get(language, 0) + byte_count

ranked_languages = sorted(
    ((language, count) for language, count in language_bytes.items() if count > 0),
    key=lambda item: item[1],
    reverse=True,
)
if not ranked_languages:
    raise RuntimeError("No language data was returned for the public repositories.")

total_bytes = sum(count for _, count in ranked_languages)
displayed_languages = []
other_bytes = 0
for language, byte_count in ranked_languages:
    if byte_count / total_bytes < 0.005:
        other_bytes += byte_count
    else:
        displayed_languages.append((language, byte_count))
if other_bytes:
    displayed_languages.append(("Other", other_bytes))
chart_height = max(200, 95 + len(displayed_languages) * 19)

colors = {
    "C#": "#178600",
    "C": "#555555",
    "C++": "#f34b7d",
    "CSS": "#563d7c",
    "HTML": "#e34c26",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "Kotlin": "#a97bff",
    "PowerShell": "#012456",
    "Python": "#3572a5",
    "Rust": "#dea584",
    "Shell": "#89e051",
    "TypeScript": "#3178c6",
    "XML": "#0060ac",
    "Other": "#8b949e",
}
palette = ["#8250df", "#bf3989", "#1a7f37", "#d1242f", "#0969da"]

bar_x = 24
bar_width = 292
bar_offset = 0
bar_segments = []
rows = []
for index, (language, byte_count) in enumerate(displayed_languages):
    if index == len(displayed_languages) - 1:
        segment_width = bar_width - bar_offset
    else:
        segment_width = bar_width * byte_count / total_bytes
    color = colors.get(language, palette[index % len(palette)])
    bar_segments.append(
        f'<rect x="{bar_x + bar_offset:.2f}" y="56" '
        f'width="{segment_width:.2f}" height="10" fill="{color}"/>'
    )
    bar_offset += segment_width

    y = 84 + index * 19
    percentage = byte_count / total_bytes * 100
    escaped_language = html.escape(language, quote=True)
    rows.append(
        f'  <rect x="24" y="{y - 9}" width="10" height="10" rx="2" fill="{color}"/>\n'
        f'  <text class="label" x="42" y="{y}">{escaped_language}</text>\n'
        f'  <text class="percent" x="316" y="{y}" text-anchor="end">{percentage:.1f}%</text>'
    )

description = html.escape(
    f"Language shares by code size across public repositories owned by "
    f"{USERNAME} and {ORGANIZATION}, including forks.",
    quote=True,
)
svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="340" height="{chart_height}" viewBox="0 0 340 {chart_height}" role="img" aria-labelledby="title description">
  <title id="title">Programming language breakdown</title>
  <desc id="description">{description}</desc>
  <style>
    .title {{ font: 600 16px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif; fill: #2f80ed; }}
    .subtitle {{ font: 400 11px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif; fill: #858585; }}
    .label, .percent {{ font: 600 12px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif; fill: #434d58; }}
    .percent {{ fill: #858585; }}
  </style>
  <rect x="0.5" y="0.5" width="339" height="{chart_height - 1}" rx="5" fill="#fffefe" stroke="#e4e2e2"/>
  <text class="title" x="24" y="31">Language breakdown</text>
  <text class="subtitle" x="24" y="47">{len(repositories)} public repos - {len(ranked_languages)} languages</text>
  <clipPath id="bar-clip"><rect x="{bar_x}" y="56" width="{bar_width}" height="10" rx="5"/></clipPath>
  <g clip-path="url(#bar-clip)">{''.join(bar_segments)}</g>
{chr(10).join(rows)}
  <text class="subtitle" x="24" y="{chart_height - 9}">Share by repository language bytes - forks included</text>
</svg>
"""

output_directory = Path(__file__).resolve().parents[1] / "generated"
output_directory.mkdir(parents=True, exist_ok=True)
(output_directory / "languages.svg").write_text(svg, encoding="utf-8")
chart_version = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:12]
readme_path = output_directory.parent / "README.md"
readme = readme_path.read_text(encoding="utf-8")
readme, replacements = re.subn(
    r'src="(\./generated/languages\.svg)(?:\?v=[a-f0-9]+)?"',
    lambda match: f'src="{match.group(1)}?v={chart_version}"',
    readme,
    count=1,
)
if replacements != 1:
    raise RuntimeError("Could not find the language chart image in README.md.")
readme_path.write_text(readme, encoding="utf-8")
print(f"Generated language chart from {len(repositories)} public repositories.")

import json
import re
import subprocess
from pathlib import Path

repo = "repos/SteamTracking/GameTracking-Dota2"
manifest = "manifests/manifest_373301.txt"
catalog = Path("terrain-catalog.json")
images = Path("assets/terrains")


def api(path):
    return subprocess.check_output(
        ["gh", "api", f"{repo}/{path}", "-H", "Accept: application/vnd.github.raw+json"]
    ).decode("utf-8")


def maps(sha):
    data = api(f"contents/{manifest}?ref={sha}")
    entries = re.findall(
        r"(?im)^[ \t]*[1-9]\d*\s+\d+\s+([a-f0-9]{40})\s+\d+\s+game\\dota\\maps\\([^\\\r\n]+\.vpk)\s*$",
        data,
    )
    result = {name: digest for digest, name in entries}
    if "dota.vpk" not in result or len(result) != len(entries):
        raise ValueError("Missing dota.vpk or invalid map manifest")
    return result


def detect(required, current, history):
    missing = required - current.keys()
    if not missing:
        return {}
    for previous in history:
        if not required <= previous.keys():
            continue
        changes = {}
        for old in sorted(missing):
            digest = previous[old]
            matches = [name for name, value in current.items() if value == digest]
            if (list(previous.values()).count(digest) != 1 or len(matches) != 1
                    or matches[0] in previous or not re.fullmatch(r"dota_[a-z][a-z0-9_]*\.vpk", matches[0])):
                raise ValueError(f"Cannot verify rename of {old}. Review {sorted(missing)} manually")
            changes[old] = matches[0]
        return changes
    raise ValueError(f"No recent baseline for {sorted(missing)}")


def update(changes):
    for old, new in changes.items():
        src, dst = old[:-4] + ".png", new[:-4] + ".png"
        if (images / dst).exists():
            raise ValueError(f"Image already exists: {dst}")
        (images / src).rename(images / dst)
        for path in [catalog, Path("Dota2TerrainSwitcher.ps1"),
                     Path("Dota2TerrainSwitcherLauncher.cs"), Path("Prepare-TerrainImages.ps1")]:
            data = path.read_bytes()
            if src.encode() not in data:
                raise ValueError(f"Missing {src} in {path}")
            path.write_bytes(data.replace(old.encode(), new.encode()).replace(src.encode(), dst.encode()))
        print(f"Updated {old} -> {new}")


if __name__ == "__main__":
    rows = json.loads(catalog.read_text(encoding="utf-8-sig"))
    required = {row["file"] for row in rows}
    if not rows or len(required) != len(rows) or "dota.vpk" in required:
        raise ValueError("Invalid terrain catalog")
    commits = json.loads(api(f"commits?path={manifest}&per_page=11"))
    latest = commits[0]["sha"]
    print(f"SteamTracking manifest revision {latest}")
    current = maps(latest)
    changes = detect(required, current, (maps(c["sha"]) for c in commits[1:]))
    update(changes)
    for row in json.loads(catalog.read_text(encoding="utf-8-sig")):
        if row["file"] not in current or not (images / row["image"]).is_file():
            raise ValueError(f"Missing terrain or preview: {row['id']}")
    print(f"Matched dota.vpk and {len(rows)} terrains")

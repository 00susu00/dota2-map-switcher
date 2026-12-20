import json
import os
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
            if path.name == "Prepare-TerrainImages.ps1" and src.encode() not in data:
                continue
            if src.encode() not in data:
                raise ValueError(f"Missing {src} in {path}")
            path.write_bytes(data.replace(old.encode(), new.encode()).replace(src.encode(), dst.encode()))
        print(f"Updated {old} -> {new}")


def discover(index, current, known):
    # Require a matching inventory icon, not just a map with a dota_ prefix.
    codes = set(re.findall(
        r"(?m)^panorama/images/econ/terrain/([a-z][a-z0-9_]{0,47})_terrain_png\.vtex_c ",
        index,
    ))
    if not {"default", "journey", "ti10"} <= codes:
        raise ValueError("Unrecognized terrain icon index")
    codes -= {"default", "colosseum", "ti9"}  # legacy aliases: coloseum, jungle
    return sorted(code for code in codes if f"dota_{code}.vpk" in current
                  and f"dota_{code}.vpk" not in known)


def insert_once(path, marker, line):
    path = Path(path)
    data = path.read_bytes()
    if data.count(marker.encode()) != 1:
        raise ValueError(f"Review upstream changes in {path}")
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    path.write_bytes(data.replace(marker.encode(), line.encode() + newline + marker.encode()))


def add_terrain(code, rows):
    stem = "dota_" + code
    if any(row["id"] == code for row in rows) or (images / (stem + ".png")).exists():
        raise ValueError(f"Conflicting terrain: {code}")
    title = "幽暗沼泽" if code == "carnival" else code.replace("_", " ").title()
    row = {"id": code, "file": stem + ".vpk", "image": stem + ".png", "zh": title}
    subprocess.run(["powershell.exe", "-NoProfile", "-File", ".github/preview.ps1", code],
                   check=True)
    # Preserve the existing hand-aligned rows and independent mapping tests.
    data = catalog.read_bytes()
    end = data.rindex(b"}") + 1
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    entry = json.dumps(row, ensure_ascii=False).encode()
    catalog.write_bytes(data[:end] + b"," + newline + b"  " + entry + data[end:])
    insert_once("Dota2TerrainSwitcherLauncher.cs", '        "dota_winter.png"',
                f'        "{stem}.png",')
    insert_once("Dota2TerrainSwitcher.ps1", "            desert        = '",
                f"            '{code}' = '{stem}.vpk|{stem}.png'")
    rows.append(row)
    print(f"Added {stem}.vpk")


if __name__ == "__main__":
    rows = json.loads(catalog.read_text(encoding="utf-8-sig"))
    required = {row["file"] for row in rows}
    if not rows or len(required) != len(rows) or "dota.vpk" in required:
        raise ValueError("Invalid terrain catalog")
    latest = json.loads(api("commits/master"))["sha"]
    print(f"SteamTracking manifest revision {latest}")
    current = maps(latest)
    commits = []
    if required - current.keys():
        commits = json.loads(api(f"commits?sha={latest}&path={manifest}&per_page=11"))
    changes = detect(required, current, (maps(c["sha"]) for c in commits[1:]))
    update(changes)
    index = api(f"contents/game/dota/pak01_dir.txt?ref={latest}")
    known = (required - changes.keys()) | set(changes.values())
    additions = discover(index, current, known)
    for code in additions:
        add_terrain(code, rows)
    unpaired = sorted(name for name in current if re.fullmatch(r"dota_[a-z]\w*\.vpk", name)
                      and name not in known and name[5:-4] not in additions)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(f"### Terrain catalog ({len(rows)})\nAdded: {additions}\n\nRenames: {changes}"
                  f"\n\nUnpaired maps (not added): {unpaired}\n\nSteamTracking: {latest}", file=out)
    for row in json.loads(catalog.read_text(encoding="utf-8-sig")):
        if row["file"] not in current or not (images / row["image"]).is_file():
            raise ValueError(f"Missing terrain or preview: {row['id']}")
    print(f"Matched dota.vpk and {len(rows)} terrains")

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


TAG = "reborn-latest"
TITLE = "Reborn · последняя сборка"


def gh(*args):
    return subprocess.check_output(["gh", *args], encoding="utf-8").strip()


def api(path, method="GET", **fields):
    args = ["api", "-X", method, f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"]
    for key, value in fields.items():
        args.extend(["-f", f"{key}={value}"])
    return json.loads(gh(*args) or "null")


def select_release(releases):
    published = [
        r for r in releases if not r["draft"] and r["published_at"]
        and re.fullmatch(r"reborn-v[0-9][0-9A-Za-z._+-]*", r["tag_name"])
    ]
    if not published:
        raise RuntimeError("No published Reborn builds")
    return max(published, key=lambda r: (r["published_at"], r["id"]))


def find_asset(release, name):
    return next((a for a in release["assets"] if a["name"] == name), None)


def source_asset(release):
    suffix = f"-{release['tag_name']}.zip"
    files = [a for a in release["assets"] if a["name"].endswith(suffix)]
    if len(files) != 1 or files[0]["state"] != "uploaded" or not files[0]["size"]:
        raise RuntimeError(f"Expected one complete {suffix} archive")
    asset = files[0]
    name = asset["name"].removesuffix(suffix) + "-reborn-latest.zip"
    if not re.fullmatch(r"[a-zA-Z0-9_!.][a-zA-Z0-9_!.-]*-reborn-latest\.zip", name):
        raise RuntimeError("Unexpected archive name")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest") or ""):
        raise RuntimeError("Missing SHA-256 for the versioned ZIP")
    return asset, name


def matches(asset, source):
    return bool(asset and asset["state"] == "uploaded"
                and asset["size"] == source["size"] and asset["digest"] == source["digest"])


def download(release, source, path):
    gh("release", "download", release["tag_name"], "--pattern", source["name"], "--output", str(path))
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if path.stat().st_size != source["size"] or f"sha256:{digest}" != source["digest"]:
        raise RuntimeError("Downloaded ZIP does not match the published build")


def rename(asset, name):
    api(f"releases/assets/{asset['id']}", "PATCH", name=name)


def rotate(alias, source, path):
    name = path.name
    current = find_asset(alias, name)
    stage = path.with_name(f"{name}.pending-{source['id']}")
    pending = find_asset(alias, stage.name)
    if pending and not matches(pending, source):
        api(f"releases/assets/{pending['id']}", "DELETE")
        pending = None
    if not pending:
        path.rename(stage)
        gh("release", "upload", TAG, str(stage))
        pending = find_asset(api(f"releases/{alias['id']}"), stage.name)
    if not matches(pending, source):
        raise RuntimeError("Staged archive verification failed")
    if current:
        rename(current, f"{name}.previous-{current['id']}")
    try:
        rename(pending, name)
    except Exception:
        if current and not find_asset(api(f"releases/{alias['id']}"), name):
            rename(current, name)
        raise


def sync():
    repo = os.environ["GITHUB_REPOSITORY"]
    os.environ["GH_REPO"] = repo
    pages = gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100")
    releases = [item for page in json.loads(pages) for item in page]
    release = select_release(releases)
    source, name = source_asset(release)
    tag = release["tag_name"]
    sha = api(f"commits/{tag}")["sha"]
    notes = (f"[Скачать последнюю сборку Reborn](https://github.com/{repo}/releases/download/{TAG}/{name})"
             f"\n\n[Версия {tag.removeprefix('reborn-v')} и список изменений]({release['html_url']})")
    alias = next((r for r in releases if r["tag_name"] == TAG), None)
    if alias:
        if alias["draft"] or not alias["prerelease"] or alias.get("immutable") or alias["name"] != TITLE:
            raise RuntimeError(f"Cannot update unmanaged or locked release {TAG}")
        if any(not re.fullmatch(re.escape(name) + r"(?:\.(?:pending|previous)-\d+)?", a["name"])
               for a in alias["assets"]):
            raise RuntimeError(f"Unexpected files in {TAG}")
    elif any(r["ref"] == f"refs/tags/{TAG}" for r in api(f"git/matching-refs/tags/{TAG}")):
        raise RuntimeError(f"Tag {TAG} already exists without a release")

    if not alias or not matches(find_asset(alias, name), source):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, name)
            download(release, source, path)
            if alias:
                rotate(alias, source, path)
            else:
                gh("release", "create", TAG, str(path), "--target", sha, "--title", TITLE,
                   "--prerelease", "--latest=false", "--notes", notes)

    result = api(f"releases/tags/{TAG}")
    if not result["prerelease"] or not matches(find_asset(result, name), source):
        raise RuntimeError("Permanent download verification failed")
    ref = f"git/refs/tags/{TAG}"
    if api(f"git/ref/tags/{TAG}")["object"]["sha"] != sha:
        api(ref, "PATCH", sha=sha)
    if (result["body"] or "").replace("\r\n", "\n").strip() != notes:
        api(f"releases/{result['id']}", "PATCH", body=notes, make_latest="false")
    for asset in result["assets"]:
        if re.fullmatch(re.escape(name) + r"\.(?:pending|previous)-\d+", asset["name"]):
            api(f"releases/assets/{asset['id']}", "DELETE")
    print(f"{TAG} -> {tag}: {name} ({source['digest']})")


if __name__ == "__main__":
    sync()

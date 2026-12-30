from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import reborn_latest as latest


def release(tag, day, draft=False):
    return dict(tag_name=tag, published_at=f"2026-12-{day}T08:00:00Z", draft=draft, id=day)


def asset(name, number=1, digest="a"):
    return dict(name=name, id=number, state="uploaded", size=10, digest="sha256:" + digest * 64)


class LatestTests(unittest.TestCase):
    def test_selects_publication_time_within_reborn(self):
        newest = release("reborn-v1.2", 16)
        releases = [
            release("reborn-v1.3", 19, draft=True), release("v2.0", 18),
            release("reborn-latest", 17), release("reborn-v1.10", 15), newest,
        ]
        self.assertIs(latest.select_release(releases), newest)
        with self.assertRaises(RuntimeError):
            latest.select_release(releases[:3])

    def test_only_uses_versioned_archive(self):
        source = asset("Example-reborn-v1.2.zip")
        other = asset("Example-reborn-latest.zip", 2)
        build = release("reborn-v1.2", 16)
        build["assets"] = [other, source]
        self.assertEqual(latest.source_asset(build), (source, other["name"]))
        source["digest"] = None
        with self.assertRaises(RuntimeError):
            latest.source_asset(build)

    def test_rotation_keeps_old_download_until_upload_is_verified(self):
        self.exercise_rotation(bad_upload=True)

    def test_failed_rename_restores_old_download(self):
        self.exercise_rotation(failed_rename=True)

    def test_successful_rotation(self):
        self.exercise_rotation()

    def exercise_rotation(self, bad_upload=False, failed_rename=False):
        name = "Example-reborn-latest.zip"
        current = asset(name)
        source = asset("Example-reborn-v1.2.zip", 2, "b")
        alias = dict(id=5, assets=[current])
        renamed = []

        def upload(action, verb, tag, file):
            self.assertEqual((action, verb, tag), ("release", "upload", latest.TAG))
            self.assertEqual(current["name"], name)
            alias["assets"].append(asset(Path(file).name, 3, "a" if bad_upload else "b"))

        def rename(entry, filename):
            renamed.append(entry["id"])
            if failed_rename and entry["id"] == 3:
                raise RuntimeError("rename failed")
            entry["name"] = filename

        with tempfile.TemporaryDirectory() as temp, patch.object(latest, "gh", upload), \
                patch.object(latest, "api", return_value=alias), patch.object(latest, "rename", rename):
            path = Path(temp, name)
            path.touch()
            if bad_upload or failed_rename:
                with self.assertRaises(RuntimeError):
                    latest.rotate(alias, source, path)
                self.assertIs(latest.find_asset(alias, name), current)
                self.assertEqual(renamed, [] if bad_upload else [1, 3, 1])
            else:
                latest.rotate(alias, source, path)
                self.assertTrue(latest.matches(latest.find_asset(alias, name), source))
                self.assertEqual(renamed, [1, 3])

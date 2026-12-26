"""Tests for local patches on vendored skills: applied in order, and a stale one fails the run after every skill is tried."""
from __future__ import annotations

import contextlib
import difflib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import vendor  # noqa: E402

PATH = "skills/demo/SKILL.md"
ORIGINAL = "---\nname: demo\ndescription: Demo. Use when testing.\n---\nRead `../other/notes.md` first.\nThen use other-skill.\n"
STEP_ONE = ORIGINAL.replace("Read `../other/notes.md` first.", "Read the notes first.")
STEP_TWO = STEP_ONE.replace("Then use other-skill.", "Then carry on.")


def write_patch(directory: Path, name: str, old: str, new: str) -> Path:
    """A patch as the repo stores it: a line on why, then a diff in upstream paths."""
    diff = difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{PATH}", f"b/{PATH}")
    patch = directory / name
    patch.write_text(f"Drop a pointer to a skill the hub leaves out.\n\ndiff --git a/{PATH} b/{PATH}\n" + "".join(diff), encoding="utf-8")
    return patch


class LocalPatches(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.work, self.patches = root / "upstream", root / "patches"
        self.patches.mkdir()
        vendor.git("init", "--quiet", str(self.work))
        (self.work / PATH).parent.mkdir(parents=True)
        (self.work / PATH).write_text(ORIGINAL, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, *patches: Path) -> dict:
        return {"name": "demo", "repo": "someone/skills", "patches": [str(p) for p in patches]}

    def test_patches_apply_in_listed_order(self):
        # The second patch's context only exists after the first has applied.
        first = write_patch(self.patches, "1.patch", ORIGINAL, STEP_ONE)
        second = write_patch(self.patches, "2.patch", STEP_ONE, STEP_TWO)
        vendor.apply_patches(self.entry(first, second), "a" * 40, self.work)
        self.assertEqual((self.work / PATH).read_text(encoding="utf-8"), STEP_TWO)

    def test_patch_that_no_longer_applies_stops_the_run(self):
        stale = write_patch(self.patches, "stale.patch", STEP_ONE, STEP_TWO)
        with self.assertRaises(RuntimeError) as caught:
            vendor.apply_patches(self.entry(stale), "b" * 40, self.work)
        self.assertIn("stale.patch no longer applies to someone/skills@bbbbbbb", str(caught.exception))
        self.assertEqual((self.work / PATH).read_text(encoding="utf-8"), ORIGINAL)

    def test_entry_without_patches_is_untouched(self):
        vendor.apply_patches({"name": "demo", "repo": "someone/skills"}, "c" * 40, self.work)
        self.assertEqual((self.work / PATH).read_text(encoding="utf-8"), ORIGINAL)

    def test_an_update_keeps_a_skill_with_a_stale_patch_and_moves_the_others(self):
        skills = [{"name": n, "repo": "someone/skills", "rev": "a" * 40} for n in ("stale", "fine")]

        def fetch(entry, rev, dest):
            if entry["name"] == "stale":
                raise vendor.StalePatch("stale: x.patch no longer applies")

        output = self.work / "output"
        with mock.patch.multiple(vendor, load_vendor=lambda: {"skills": skills}, save_vendor=mock.DEFAULT, fetch=fetch,
                                 remote_head=lambda entry: "b" * 40, SKILLS_DIR=self.work / "skills"), \
                mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
            vendor.cmd_sync([], True, None)
            self.assertEqual(["a" * 40, "b" * 40], [e["rev"] for e in skills])
            self.assertEqual("changed=true\nheld=stale\n", output.read_text(encoding="utf-8"))
            with self.assertRaises(vendor.StalePatch):
                vendor.cmd_sync([], False, None)

    def stale_among_fine(self):
        """vendor.py's surroundings for four skills, of which the first and third have a stale patch."""
        names = ("stale-one", "fine-one", "stale-two", "fine-two")
        skills = [{"name": n, "repo": "someone/skills", "rev": "a" * 40} for n in names]
        fetched = []

        def fetch(entry, rev, dest):
            fetched.append(entry["name"])
            if entry["name"].startswith("stale"):
                raise vendor.StalePatch(f"{entry['name']}: x.patch no longer applies")

        return fetched, mock.patch.multiple(vendor, load_vendor=lambda: {"skills": skills}, save_vendor=mock.DEFAULT,
                                            fetch=fetch, SKILLS_DIR=self.work / "skills")

    def test_a_sync_at_the_pins_tries_every_skill_and_fails_with_every_stale_patch(self):
        fetched, surroundings = self.stale_among_fine()
        with surroundings, mock.patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(vendor.StalePatch) as caught:
                vendor.cmd_sync([], False, None)
        self.assertEqual(["stale-one", "fine-one", "stale-two", "fine-two"], fetched)
        self.assertEqual("stale-one: x.patch no longer applies\nstale-two: x.patch no longer applies", str(caught.exception))

    def test_verify_checks_every_skill_and_lists_every_stale_patch_at_the_end(self):
        fetched, surroundings = self.stale_among_fine()
        with surroundings, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(1, vendor.cmd_verify())
        self.assertEqual(["stale-one", "fine-one", "stale-two", "fine-two"], fetched)
        self.assertEqual(["2 stale patches:", "  stale-one: x.patch no longer applies", "  stale-two: x.patch no longer applies"],
                         out.getvalue().splitlines()[-3:])


if __name__ == "__main__":
    unittest.main()

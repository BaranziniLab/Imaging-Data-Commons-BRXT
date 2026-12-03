"""The builder accepts one approved repository rename and nothing else."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
_spec = importlib.util.spec_from_file_location("build_brxt", ROOT / "scripts" / "build_brxt.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)

NAME = "idcagent"
OLD = "https://github.com/BaranziniLab/IDCAgent"
NEW = "https://github.com/BaranziniLab/biorouter-imaging-data-commons"


class RepositoryIdentity(unittest.TestCase):
    def refused(self, previous, repository, version):
        with self.assertRaises(build.Refused):
            build.check_repository(NAME, previous, repository, version)

    def test_unchanged_repository_passes(self):
        build.check_repository(NAME, {"repository": NEW, "version": "1.2.3"}, NEW, "1.2.4")
        build.check_repository(NAME, {"repository": OLD, "version": "1.2.3"}, OLD, "1.2.4")

    def test_approved_rename_passes_in_a_patch_release(self):
        build.check_repository(NAME, {"repository": OLD, "version": "1.2.3"}, NEW, "1.2.4")

    def test_rename_needs_a_patch_release(self):
        self.refused({"repository": OLD, "version": "1.2.3"}, NEW, "1.3.0")
        self.refused({"repository": OLD, "version": "1.2.3"}, NEW, "2.2.4")

    def test_rename_needs_a_numeric_previous_version(self):
        for previous_version in (None, 3, ["1.2.3"], "1.2"):
            previous = {"repository": OLD}
            if previous_version is not None:
                previous["version"] = previous_version
            self.refused(previous, NEW, "1.2.4")

    def test_reverse_and_other_urls_are_refused(self):
        self.refused({"repository": NEW, "version": "1.2.3"}, OLD, "1.2.4")
        self.refused({"repository": OLD, "version": "1.2.3"}, "https://github.com/BaranziniLab/other", "1.2.4")
        self.refused({"repository": "https://github.com/BaranziniLab/other", "version": "1.2.3"}, NEW, "1.2.4")

    def test_manifest_points_at_the_canonical_repository(self):
        import json

        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["repository"], NEW)


if __name__ == "__main__":
    unittest.main()

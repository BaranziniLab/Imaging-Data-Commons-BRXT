"""Guard the reviewed IDC client identity without importing the extension."""

import ast
import unittest
from pathlib import Path

UPSTREAM = Path(__file__).resolve().parents[1] / "src" / "idcagent" / "upstream.py"
CLIENT_NAME = '"Biorouter Imaging Data Commons"'
USER_AGENT = (
    'f"BiorouterImagingDataCommons/{__version__} (Biorouter extension; '
    'https://github.com/BaranziniLab/biorouter-imaging-data-commons)"'
)


class IdentityStrings(unittest.TestCase):
    def assert_identity(self, source):
        module = ast.parse(source)
        for name, expression in (("CLIENT_NAME", CLIENT_NAME), ("USER_AGENT", USER_AGENT)):
            assignments = [
                node.value
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
            ]
            self.assertEqual(len(assignments), 1, name)
            self.assertEqual(
                ast.dump(assignments[0]), ast.dump(ast.parse(expression, mode="eval").body), name
            )

    def test_upstream_uses_reviewed_identity(self):
        self.assert_identity(UPSTREAM.read_text(encoding="utf-8"))

    def test_identity_drift_is_rejected(self):
        reviewed = f"CLIENT_NAME = {CLIENT_NAME}\nUSER_AGENT = {USER_AGENT}\n"
        changes = (
            ("Biorouter Imaging Data Commons", "Example Client"),
            ("BiorouterImagingDataCommons/", "ExampleClient/"),
            ("__version__", "example_version"),
            ("https://github.com/BaranziniLab/biorouter-imaging-data-commons", "https://example.invalid"),
        )
        for original, replacement in changes:
            with self.subTest(original=original), self.assertRaises(AssertionError):
                self.assert_identity(reviewed.replace(original, replacement))

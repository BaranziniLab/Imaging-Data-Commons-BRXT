"""Check the release rules, then build the extension bundle.

Writes dist/<id>.brxt, dist/<id>-X.Y.Z.brxt (the same bytes) and dist/SHA256SUMS.

    uv run python scripts/build_brxt.py                  # check and build
    uv run python scripts/build_brxt.py --check          # check only
    uv run python scripts/build_brxt.py --previous old.brxt

This is the wrapper variant of the BRXT adapter kit's build script, for an
extension that launches or wraps an upstream MCP server instead of declaring
HTTP targets. It refuses unless:

* manifest.json, pyproject.toml, src/<package>/__init__.py and the README's
  "Current version" line carry the same X.Y.Z;
* manifest.json, README.md, LICENSE, NOTICE, pyproject.toml, uv.lock and
  src/<package>/ are present, and uv.lock was made for this version;
* every secret has no default and is not auto propagated;
* the bundled skills are exactly the ones the manifest declares, and every
  skill path in --previous is still present (an in place update never deletes a
  file, so a dropped skill would keep its old text forever);
* the server starts over stdio and lists exactly the pinned tool set in
  tests/expected_tools.json, and manifest.tools_count is its size;
* with --previous, the name is unchanged and the version moved forward; the
  repository is unchanged or is the approved rename from the legacy URL to the
  canonical one, in a patch release.

The bundle is built from an explicit allowlist with fixed timestamps, so the
same tree always gives the same bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from mcp_stdio import McpStdio, clean_env  # noqa: E402

REQUIRED_FILES = ("manifest.json", "README.md", "LICENSE", "NOTICE", "pyproject.toml", "uv.lock")
OPTIONAL_FILES = ("THIRD-PARTY-NOTICES.md",)
SOURCE_SUFFIXES = (".py", ".json", ".txt")
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
VERSION = re.compile(r"\d+\.\d+\.\d+")
ENV = re.compile(r"[A-Z][A-Z0-9_]{0,127}")
README_VERSION = re.compile(r"Current version: \*\*(\d+\.\d+\.\d+)\*\*")
INIT_VERSION = re.compile(r'(?m)^__version__ = "([^"]+)"')
ZIP_TIME = (2020, 1, 1, 0, 0, 0)


# The approved BAAM rename for this extension (December 2026, owner answer 36).
# The old URL is the exact value in the published release manifests, which
# predate the GitHub rename. Keyed by the unchanged manifest name.
APPROVED_REPOSITORY_RENAMES = {
    "idcagent": (
        "https://github.com/BaranziniLab/IDCAgent",
        "https://github.com/BaranziniLab/biorouter-imaging-data-commons",
    ),
}


class Refused(SystemExit):
    def __init__(self, message: str) -> None:
        super().__init__(f"build_brxt: refused: {message}")
        self.message = message


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def check_repository(name: str, previous_manifest: dict[str, Any], repository: str, version: str) -> None:
    """Refuse a repository change unless it is the approved rename in a patch release."""
    previous_repository = previous_manifest.get("repository")
    if previous_repository == repository:
        return
    if APPROVED_REPOSITORY_RENAMES.get(name) != (previous_repository, repository):
        raise Refused("the manifest repository changed since the previous release.")
    previous_version = previous_manifest.get("version")
    if (
        not isinstance(previous_version, str)
        or not VERSION.fullmatch(previous_version)
        or _version_tuple(previous_version)[:2] != _version_tuple(version)[:2]
    ):
        raise Refused("an approved manifest repository change requires a patch release.")


def _frontmatter_name(text: str) -> Optional[str]:
    match = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not match:
        return None
    for line in match.group(1).splitlines():
        if line.startswith("name:"):
            return line.split(":", 1)[1].strip().strip("'\"")
    return None


def expected_tools(root: Path) -> dict[str, Any]:
    return json.loads((root / "tests" / "expected_tools.json").read_text(encoding="utf-8"))


def probe_tools(root: Path, package: str) -> list[dict[str, Any]]:
    """Start the server the way Biorouter does (over stdio) and list its tools."""

    pinned = expected_tools(root)
    with tempfile.TemporaryDirectory() as tmp:
        env = clean_env({k: str(v).replace("{tmp}", tmp) for k, v in (pinned.get("probe_env") or {}).items()})
        with McpStdio(
            [sys.executable, "-m", package],
            env=env,
            cwd=tmp,
            timeout=float(pinned.get("probe_timeout", 300)),
            stderr_path=Path(tmp) / "stderr.log",
        ) as client:
            return client.list_tools()


def check(root: Path, previous: Optional[Path] = None, *, probe: bool = True) -> tuple[dict[str, Any], list[Path]]:
    """Run every rule and return the manifest and the files to bundle."""

    for filename in REQUIRED_FILES:
        if not (root / filename).is_file():
            raise Refused(f"{filename} is missing.")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")).get("project", {})
    for key in ("name", "display_name", "description", "version", "entry_point", "repository"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise Refused(f"manifest.json needs {key}.")
    name, version = manifest["name"], manifest["version"]
    if not NAME.fullmatch(name):
        raise Refused(f"manifest name {name!r} is not a valid extension name.")
    if not VERSION.fullmatch(version):
        raise Refused(f"manifest version {version!r} is not X.Y.Z.")
    package = name.replace("-", "_")
    source = root / "src" / package
    if not source.is_dir():
        raise Refused(f"src/{package}/ is missing.")

    init_text = (source / "__init__.py").read_text(encoding="utf-8") if (source / "__init__.py").is_file() else ""
    init_match = INIT_VERSION.search(init_text)
    readme_match = README_VERSION.search((root / "README.md").read_text(encoding="utf-8"))
    versions = {
        "manifest.json": version,
        "pyproject.toml": project.get("version"),
        f"src/{package}/__init__.py": init_match.group(1) if init_match else None,
        "README.md (Current version line)": readme_match.group(1) if readme_match else None,
    }
    if len(set(versions.values())) != 1:
        raise Refused(f"the versions disagree: {versions}. Run scripts/version.py.")
    if project.get("name") != name:
        raise Refused("pyproject project.name must equal the manifest name.")
    if manifest["entry_point"] not in (project.get("scripts") or {}):
        raise Refused("the manifest entry_point is not a pyproject script.")

    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    own = [p for p in lock.get("package") or [] if p.get("name") == name]
    if not own or own[0].get("version") != version:
        raise Refused("uv.lock was made for another version of this project. Run uv lock.")

    env_vars = manifest.get("env_vars")
    if not isinstance(env_vars, list):
        raise Refused("manifest env_vars must be a list.")
    declared: set[str] = set()
    for item in env_vars:
        key = item.get("key", "") if isinstance(item, dict) else ""
        if not ENV.fullmatch(key):
            raise Refused(f"env var {key!r} is not an upper case name.")
        if key in declared:
            raise Refused(f"env var {key} is declared twice.")
        if item.get("secret") and item.get("default"):
            raise Refused(f"secret {key} must not have a default.")
        if item.get("secret") and item.get("auto_propagate"):
            raise Refused(f"secret {key} must not be auto propagated from the machine.")
        declared.add(key)

    skills_dir = root / "skills"
    found = sorted(p.parent.name for p in skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []
    declared_skills = sorted(s["name"] for s in manifest.get("skills") or [])
    if found != declared_skills:
        raise Refused(f"bundled skills {found} differ from the manifest's {declared_skills}.")
    for skill in found:
        if _frontmatter_name((skills_dir / skill / "SKILL.md").read_text(encoding="utf-8")) != skill:
            raise Refused(f"skills/{skill}/SKILL.md must name itself {skill} in its frontmatter.")

    if previous is not None:
        with zipfile.ZipFile(previous) as archive:
            previous_names = set(archive.namelist())
            previous_manifest = json.loads(archive.read("manifest.json"))
        if previous_manifest.get("name") != name:
            raise Refused("the manifest name changed since the previous release.")
        check_repository(name, previous_manifest, manifest["repository"], version)
        previous_version = str(previous_manifest.get("version", "0.0.0"))
        previous_core = re.match(r"\d+\.\d+\.\d+", previous_version)
        if previous_core and _version_tuple(version) <= _version_tuple(previous_core.group(0)):
            raise Refused(f"version {version} does not move forward from {previous_version}.")
        previous_skills = {n for n in previous_names if n.startswith("skills/") and n.endswith("/SKILL.md")}
        current_skills = {f"skills/{s}/SKILL.md" for s in found}
        missing = sorted(previous_skills - current_skills)
        if missing:
            raise Refused(
                f"the previous release bundled {missing}. Keep every bundled skill path "
                "(rewrite it as a moved notice if it is no longer needed)."
            )

    pinned = sorted(expected_tools(root)["tools"])
    if manifest.get("tools_count") != len(pinned):
        raise Refused(f"manifest tools_count is {manifest.get('tools_count')}, the pinned tool set has {len(pinned)}.")
    if probe:
        listed = sorted(t["name"] for t in probe_tools(root, package))
        if listed != pinned:
            raise Refused(
                f"the server lists {listed}, the pinned tool set is {pinned}. "
                "Review the change, then update tests/expected_tools.json and tools_count."
            )

    files = [root / f for f in REQUIRED_FILES]
    files += [root / f for f in OPTIONAL_FILES if (root / f).is_file()]
    files += sorted(
        p
        for p in source.rglob("*")
        if p.is_file() and p.suffix in SOURCE_SUFFIXES and "__pycache__" not in p.parts
    )
    files += [skills_dir / s / "SKILL.md" for s in found]
    for path in files:
        if path.is_symlink():
            raise Refused(f"{path.relative_to(root)} is a symbolic link.")
        relative = path.relative_to(root).as_posix()
        if any(part.startswith(".") for part in Path(relative).parts):
            raise Refused(f"{relative} is a hidden path.")
    return manifest, files


def build(root: Path, out: Path, files: list[Path], manifest: dict[str, Any]) -> tuple[Path, Path, str]:
    name, version = manifest["name"], manifest["version"]
    out.mkdir(parents=True, exist_ok=True)
    stable = out / f"{name}.brxt"
    versioned = out / f"{name}-{version}.brxt"
    with zipfile.ZipFile(stable, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
            info = zipfile.ZipInfo(path.relative_to(root).as_posix(), date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
    data = stable.read_bytes()
    versioned.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  {stable.name}\n{digest}  {versioned.name}\n", encoding="utf-8")
    return stable, versioned, digest


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--previous", type=Path, help="the previous release's <id>.brxt, for the skill path and identity checks")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--check", action="store_true", help="run the checks and write nothing")
    args = parser.parse_args(argv)
    manifest, files = check(ROOT, args.previous)
    if args.check:
        print(f"{manifest['name']} {manifest['version']}: every release check passed ({len(files)} files).")
        return 0
    stable, versioned, digest = build(ROOT, args.out, files, manifest)
    print(f"{stable.name} and {versioned.name}: {len(files)} files, {stable.stat().st_size} bytes, SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Keep runtime imports and data in both Docker and SSH deployment packages."""

import ast
import shlex
from pathlib import Path


ROOT = Path(__file__).parents[1]


def runtime_files():
    """Follow local imports from the server, including adjacent data files."""
    pending = [ROOT / "app.py"]
    found = set()
    while pending:
        path = pending.pop()
        if path.name in found:
            continue
        found.add(path.name)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                modules = []
            for module in modules:
                local = ROOT / (module.split(".")[0] + ".py")
                if local.is_file():
                    pending.append(local)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "with_name" and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                data = ROOT / node.args[0].value
                assert data.is_file(), f"Missing runtime data: {data.name}"
                found.add(data.name)
    return found | {"requirements.txt", "static"}


def docker_sources():
    sources = set()
    for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
        parts = shlex.split(line)
        if parts and parts[0].upper() == "COPY":
            sources.update(parts[1:-1])
    return sources


def test_docker_copies_all_runtime_dependencies():
    assert runtime_files() <= docker_sources()


def test_docker_context_allows_every_copy_source():
    # This project uses a deny-all context with explicit root-file exceptions.
    rules = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert rules[0] == "*"
    for source in docker_sources():
        assert (ROOT / source).exists(), f"Missing COPY source: {source}"
        if (ROOT / source).is_dir():
            assert f"!{source}/" in rules
            assert f"!{source}/**" in rules
        else:
            assert f"!{source}" in rules, f"Docker context excludes {source}"


def test_ssh_archive_contains_docker_build_inputs():
    script = (ROOT / "deploy.sh").read_text(encoding="utf-8")
    archive = next(line for line in script.splitlines() if "tar -czf - " in line)
    sources = set(shlex.split(archive.split("tar -czf - ", 1)[1].split("|", 1)[0]))
    assert docker_sources() | {"Dockerfile", ".dockerignore"} <= sources

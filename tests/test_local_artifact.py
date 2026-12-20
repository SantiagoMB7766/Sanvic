import importlib.util
import json
from pathlib import Path
import subprocess
import zipfile

import pytest

pytest.importorskip("tomllib")

spec = importlib.util.spec_from_file_location(
    "local_artifact", Path(__file__).resolve().parents[1] / "tools/local_artifact.py",
)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_snapshot_is_reproducible_and_excludes_models_and_data(tmp_path):
    repo = tmp_path / "source"
    repo.mkdir()
    files = {
        "pyproject.toml": '[project]\nversion="1.0.0"\nrequires-python=">=3.12"\n',
        "README.md": "example", "SECURITY.md": "example", "THIRD_PARTY_NOTICES.md": "example",
        "docs/LOCAL_OPS.md": "example", "docs/BACKEND.md": "example",
        "requirements-dev.lock": "example==1.0 --hash=sha256:" + "a" * 64,
        "sanvic/__init__.py": "", "frontend/.nvmrc": "26.14.0",
        "frontend/package-lock.json": '{"packages":{"":{}}}', "frontend/data/private.json": "{}",
        "models/sample.onnx": "not for distribution",
    }
    for name, value in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    for arguments in (["init", "-q"], ["add", "."], ["-c", "user.name=Test", "-c",
                       "user.email=test@example.invalid", "commit", "-qm", "Synthetic input"]):
        subprocess.run(["git", "-C", str(repo), *arguments], check=True)
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    digest = tool.build(repo, "HEAD", first)
    assert tool.build(repo, "HEAD", second) == digest
    assert first.read_bytes() == second.read_bytes()
    assert tool.verify(first, digest)["valid"]
    comparison = tool.compare(first, digest, second, digest)
    assert comparison["backend_sources_changed"] == []
    assert comparison["backend_activation_approved"] is False
    with zipfile.ZipFile(first) as archive:
        assert "models/sample.onnx" not in archive.namelist()
        assert "frontend/data/private.json" not in archive.namelist()
        entries = [(member, archive.read(member)) for member in archive.infolist()]

    # R02: a broken update must leave the independently pinned baseline usable.
    backend = repo / "sanvic/backend"
    backend.mkdir()
    (backend / "storage.py").write_text("# candidate")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c",
                    "user.email=test@example.invalid", "commit", "-qm", "Candidate"], check=True)
    candidate = tmp_path / "candidate.zip"
    pin = tool.build(repo, "HEAD", candidate)
    delta = tool.compare(first, digest, candidate, pin)
    assert delta["sqlite_storage_source_changed"]
    assert not delta["backend_activation_approved"]
    with candidate.open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="huella"):
        tool.compare(first, digest, candidate, pin)
    candidate.unlink()
    assert tool.verify(first, digest)["valid"]
    assert first.read_bytes() == second.read_bytes()

    forged = tmp_path / "forged.zip"
    with zipfile.ZipFile(forged, "w") as archive:
        for member, content in entries:
            if member.filename == "MANIFEST.json":
                manifest = json.loads(content)
                sbom = b"{}"
                manifest["files"]["SBOM.cdx.json"] = {"bytes": len(sbom), "sha256": tool._hash(sbom)}
                content = tool._json(manifest)
            if member.filename == "SBOM.cdx.json":
                content = sbom
            archive.writestr(member, content)
    with pytest.raises(ValueError, match="SBOM"):
        tool.verify(forged, tool._hash(forged.read_bytes()))
    with pytest.raises(FileExistsError):
        tool.build(repo, "HEAD", first)
    with first.open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="huella"):
        tool.verify(first, digest)


@pytest.mark.parametrize("names", [
    {"frontend/src/One.ts", "frontend/src/one.ts"},
    {"frontend/src/lib.ts", "frontend/src/lib.ts/Module.ts"},
    {"frontend/src/Components/One.ts", "frontend/src/components/Two.ts"},
])
def test_extraction_rejects_case_aliases_and_file_directory_collisions(names):
    with pytest.raises(ValueError, match="Rutas ambiguas"):
        tool._validate_tree(names)

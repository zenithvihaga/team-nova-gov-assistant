"""Production-shaped fixtures for the manifest loader's safety checks."""

import json
from pathlib import Path

import pytest

from app.ai.prompt_loader import PromptLoadError, PromptLoader
from app.config import GEMINI_MODEL, Settings


def make_fixture(root: Path, status: str = "ready") -> None:
    """Create a production-shaped manifest with ready and planned features."""
    (root / "f02").mkdir()
    (root / "common").mkdir()
    manifest = {
        "manifest_version": "1.0.0", "project": "Synthetic",
        "model_target": GEMINI_MODEL, "google_search_grounding": False,
        "common": {
            "schema": "common/schema.json",
            "sample_response": "common/sample.json",
        },
        "features": {
            "F01": {
                "id": "F01", "type": "ai_feature", "status": "planned",
                "version": "1.0.0", "files": {},
            },
            "F02": {
                "id": "F02", "type": "ai_feature", "status": status,
                "version": "1.0.0", "files": {
                        "system_instruction": "f02/system_instruction.txt",
                        "schema": "f02/schema.json", "sample_output": "f02/sample_output.json",
                        "test_cases": "f02/test_cases.json",
                    }},
            "F11": {
                "id": "F11", "type": "cross_cutting", "status": "ready",
                "version": "1.0.0", "files": {},
            },
        },
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "f02/system_instruction.txt").write_text("Route synthetic request.", encoding="utf-8")
    (root / "f02/schema.json").write_text('{"type":"object"}', encoding="utf-8")
    (root / "f02/sample_output.json").write_text('{"service_id":"SVC-001"}', encoding="utf-8")
    (root / "f02/test_cases.json").write_text('{"test_cases":[]}', encoding="utf-8")
    (root / "common/schema.json").write_text('{"type":"object"}', encoding="utf-8")
    (root / "common/sample.json").write_text('{"status":"success"}', encoding="utf-8")


def test_loads_synthetic_ready_feature(tmp_path: Path) -> None:
    """Load the approved file kinds through the configured root."""
    make_fixture(tmp_path)
    value = PromptLoader(Settings(ai_prompts_dir=tmp_path)).load()
    assert value.feature_id == "F02"
    assert value.system_instruction == "Route synthetic request."
    assert value.sample_output == {"service_id": "SVC-001"}
    assert value.model_target == GEMINI_MODEL
    assert value.google_search_grounding is False
    assert value.test_cases == {"test_cases": []}


@pytest.mark.parametrize("mutation", [
    "missing", "invalid-json", "planned", "traversal", "absolute",
    "missing-file", "large", "forward-absolute",
])
def test_rejects_bad_manifests(tmp_path: Path, mutation: str) -> None:
    """Fail closed on absent, malformed, planned, oversized and unsafe artifacts."""
    make_fixture(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    if mutation == "missing":
        manifest_path.unlink()
    elif mutation == "invalid-json":
        manifest_path.write_text("{", encoding="utf-8")
    elif mutation == "large":
        manifest_path.write_text(" " * 64_001, encoding="utf-8")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entry = manifest["features"]["F02"]
        if mutation == "planned":
            entry["status"] = "planned"
        elif mutation == "traversal":
            entry["files"]["schema"] = "../outside.json"
        elif mutation == "forward-absolute":
            entry["files"]["schema"] = (tmp_path / "f02/schema.json").as_posix()
        elif mutation == "absolute":
            entry["files"]["schema"] = str(tmp_path / "f02/schema.json")
        else:
            entry["files"]["schema"] = "f02/absent.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PromptLoadError) as error:
        PromptLoader(Settings(ai_prompts_dir=tmp_path)).load()
    assert str(tmp_path) not in str(error.value)


def test_rejects_symlink_escape(tmp_path: Path) -> None:
    """Do not follow an artifact symlink outside the prompt root."""
    make_fixture(tmp_path)
    outside = tmp_path.parent / "synthetic-outside.json"
    outside.write_text('{"type":"object"}', encoding="utf-8")
    target = tmp_path / "f02/schema.json"
    target.unlink()
    try:
        target.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable on this host")
    with pytest.raises(PromptLoadError):
        PromptLoader(Settings(ai_prompts_dir=tmp_path)).load()



@pytest.mark.parametrize("bad", [
    '{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e999}',
    '{"a":' + '[' * 300 + '0' + ']' * 300 + '}',
])
def test_rejects_malformed_json(bad: str) -> None:
    """Reject duplicate, nonfinite and deeply nested JSON."""
    with pytest.raises(PromptLoadError):
        PromptLoader._json(bad)


@pytest.mark.parametrize("path", [
    "C:/windows/file.json", "C:relative.json", "f02/file.json:stream",
    "f02/CON", "f02/../schema.json", "\\\\server\\share",
])
def test_rejects_cross_platform_paths(tmp_path: Path, path: str) -> None:
    """Reject Windows path forms even on another operating system."""
    with pytest.raises(PromptLoadError):
        PromptLoader(Settings(ai_prompts_dir=tmp_path))._artifact(path, 100)

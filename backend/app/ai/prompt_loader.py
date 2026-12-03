"""Bounded loader for the AI team's versioned prompt manifest."""

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from app.config import (
    GEMINI_MODEL, GOOGLE_SEARCH_GROUNDING_ENABLED, Settings, get_settings,
)

_MAX_MANIFEST = 256_000
_MAX_INSTRUCTION = 128_000
_MAX_JSON = 512_000
_MAX_DEPTH = 64
_FEATURE_ID = re.compile(r"F(?:0[1-9]|1[01])\Z")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")


class PromptLoadError(RuntimeError):
    """Report invalid or unavailable prompt artifacts without path disclosure."""


@dataclass(frozen=True)
class PromptArtifacts:
    """Hold validated F02 files and the applicable manifest metadata."""

    feature_id: str
    version: str
    system_instruction: str
    schema: dict[str, Any]
    sample_output: dict[str, Any]
    test_cases: dict[str, Any]
    common_schema: dict[str, Any]
    common_sample_response: dict[str, Any]
    model_target: str
    google_search_grounding: bool


class PromptLoader:
    """Load ready AI feature artifacts from a trusted deployment directory.

    The configured root and its contents must be controlled by deployment
    administrators and kept immutable while the service runs. Path resolution
    blocks traversal and symlink escapes, but cannot prevent a concurrent
    filesystem change between validation and opening.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._root = (settings or get_settings()).ai_prompts_dir

    @staticmethod
    def _read(path: Path, limit: int) -> str:
        try:
            with path.open("rb") as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                raise PromptLoadError("Prompt artifact unavailable.")
            return data.decode("utf-8")
        except (OSError, UnicodeError):
            raise PromptLoadError("Prompt artifact unavailable.") from None

    @staticmethod
    def _json(raw: str) -> dict[str, Any]:
        def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate key")
                result[key] = value
            return result

        def reject_constant(_value: str) -> None:
            raise ValueError("Nonfinite value")

        def finite_float(value: str) -> float:
            parsed = float(value)
            if not math.isfinite(parsed):
                raise ValueError("Nonfinite value")
            return parsed

        try:
            value = json.loads(
                raw, object_pairs_hook=unique_pairs, parse_constant=reject_constant,
                parse_float=finite_float,
            )
        except (ValueError, TypeError, RecursionError):
            raise PromptLoadError("Invalid prompt artifact.") from None
        if not isinstance(value, dict):
            raise PromptLoadError("Invalid prompt artifact.")
        pending: list[tuple[object, int]] = [(value, 0)]
        while pending:
            node, depth = pending.pop()
            if depth > _MAX_DEPTH:
                raise PromptLoadError("Invalid prompt artifact.")
            if isinstance(node, dict):
                pending.extend((item, depth + 1) for item in node.values())
            elif isinstance(node, list):
                pending.extend((item, depth + 1) for item in node)
        return value

    def _artifact(self, relative: object, limit: int) -> str:
        if type(relative) is not str or not relative or "\\" in relative:
            raise PromptLoadError("Invalid prompt artifact.")
        posix = PurePosixPath(relative)
        windows = PureWindowsPath(relative)
        parts = relative.split("/")
        reserved = re.compile(
            r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$"
        )
        if (
            posix.is_absolute() or windows.anchor or ":" in relative
            or any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts)
            or any(reserved.fullmatch(part) for part in parts)
            or any(char in '<>"|?*' or ord(char) < 32 or ord(char) == 127 for char in relative)
        ):
            raise PromptLoadError("Invalid prompt artifact.")
        try:
            root = self._root.resolve(strict=True)
            target = (root / Path(*parts)).resolve(strict=True)
            if not target.is_relative_to(root) or not target.is_file():
                raise PromptLoadError("Invalid prompt artifact.")
        except (OSError, RuntimeError, ValueError):
            raise PromptLoadError("Invalid prompt artifact.") from None
        return self._read(target, limit)

    def load(self, feature_id: str = "F02") -> PromptArtifacts:
        """Load one ready executable feature from the production manifest."""
        if type(feature_id) is not str or not _FEATURE_ID.fullmatch(feature_id):
            raise PromptLoadError("Unsupported feature.")
        manifest = self._json(self._artifact("manifest.json", _MAX_MANIFEST))
        if (
            manifest.get("manifest_version") != "1.0.0"
            or type(manifest.get("project")) is not str
            or type(manifest.get("model_target")) is not str
            or type(manifest.get("google_search_grounding")) is not bool
            or not isinstance(manifest.get("common"), dict)
            or not isinstance(manifest.get("features"), dict)
        ):
            raise PromptLoadError("Unsupported prompt manifest.")
        entry = manifest["features"].get(feature_id)
        if not isinstance(entry, dict) or entry.get("type") != "ai_feature":
            raise PromptLoadError("Unsupported prompt feature.")
        if entry.get("status") != "ready":
            raise PromptLoadError("Prompt feature is not ready.")
        version = entry.get("version")
        files = entry.get("files")
        if (
            type(version) is not str or len(version) > 40
            or _VERSION.fullmatch(version) is None or not isinstance(files, dict)
        ):
            raise PromptLoadError("Invalid prompt feature.")
        try:
            instruction_path = files["system_instruction"]
            schema_path = files["schema"]
            sample_path = files["sample_output"]
            test_cases_path = files["test_cases"]
            common_schema_path = manifest["common"]["schema"]
            common_sample_path = manifest["common"]["sample_response"]
        except (KeyError, TypeError):
            raise PromptLoadError("Invalid prompt feature.") from None
        instruction = self._artifact(instruction_path, _MAX_INSTRUCTION)
        schema = self._json(self._artifact(schema_path, _MAX_JSON))
        sample = self._json(self._artifact(sample_path, _MAX_JSON))
        test_cases = self._json(self._artifact(test_cases_path, _MAX_JSON))
        common_schema = self._json(self._artifact(common_schema_path, _MAX_JSON))
        common_sample = self._json(self._artifact(common_sample_path, _MAX_JSON))
        if not instruction.strip() or not schema:
            raise PromptLoadError("Invalid prompt feature.")
        if (
            manifest["model_target"] != GEMINI_MODEL
            or manifest["google_search_grounding"] != GOOGLE_SEARCH_GROUNDING_ENABLED
        ):
            raise PromptLoadError("Unsupported prompt model.")
        return PromptArtifacts(
            feature_id, version, instruction, schema, sample, test_cases,
            common_schema, common_sample, manifest["model_target"],
            manifest["google_search_grounding"],
        )

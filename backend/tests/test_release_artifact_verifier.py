from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

SYNTHETIC_PDFJS_WORKER = b"/** synthetic PDF.js 6.2.108 worker */const header='%PDF-';"


def _load_script(name: str) -> ModuleType:
    scripts = Path(__file__).resolve().parents[2] / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    path = scripts / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def verifier() -> ModuleType:
    boundary = _load_script("check_content_boundary")
    boundary.PINNED_PDFJS_WORKER_SHA256 = hashlib.sha256(SYNTHETIC_PDFJS_WORKER).hexdigest()
    _load_script("check_secrets")
    return _load_script("verify_release_artifact")


@pytest.fixture(scope="module")
def auditor() -> ModuleType:
    _load_script("check_secrets")
    return _load_script("audit_release")


def _artifact(tmp_path: Path, auditor: ModuleType, *, compatibility: dict | None = None) -> Path:
    root = tmp_path / "artifact"
    frontend = root / "frontend"
    assets = frontend / "assets"
    vite = frontend / ".vite"
    wheel_dir = root / "wheel"
    openapi_dir = root / "openapi"
    migrations_dir = root / "migrations"
    source_dir = tmp_path / "source"
    package_source = source_dir / "app"
    assets.mkdir(parents=True)
    vite.mkdir()
    wheel_dir.mkdir()
    openapi_dir.mkdir()
    migrations_dir.mkdir()
    package_source.mkdir(parents=True)

    (frontend / "index.html").write_text('<div id="root"></div>\n', encoding="utf-8")
    (assets / "app-fictive.js").write_text("export const demo = true;\n", encoding="utf-8")
    (assets / "app-fictive.css").write_text(":root { color: black; }\n", encoding="utf-8")
    (assets / "pdf.worker.min-fic12345.mjs").write_bytes(SYNTHETIC_PDFJS_WORKER)
    (vite / "manifest.json").write_text(
        json.dumps(
            {
                "index.html": {
                    "file": "assets/app-fictive.js",
                    "name": "index",
                    "src": "index.html",
                    "isEntry": True,
                    "css": ["assets/app-fictive.css"],
                    "assets": ["assets/pdf.worker.min-fic12345.mjs"],
                }
            }
        ),
        encoding="utf-8",
    )
    wheel = wheel_dir / "botnote_fictive-1.0.0-py3-none-any.whl"
    operator_payload = b'"""Synthetic operator."""\nMODES = ("check", "apply")\n'
    helper_payload = b'"""Synthetic reconciliation helper."""\n'
    init_payload = b'"""Synthetic release fixture."""\n'
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("app/__init__.py", init_payload)
        archive.writestr("app/operational_sequence_tool.py", operator_payload)
        archive.writestr("app/operational_sequence_reconciliation_v1.py", helper_payload)
    (package_source / "__init__.py").write_bytes(init_payload)
    operator_source = package_source / "operational_sequence_tool.py"
    operator_source.write_bytes(operator_payload)
    helper_source = package_source / "operational_sequence_reconciliation_v1.py"
    helper_source.write_bytes(helper_payload)
    sbom = root / "imtegrale.cdx.json"
    sbom.write_text(
        json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": []}),
        encoding="utf-8",
    )
    openapi = openapi_dir / "imtegrale.openapi.json"
    openapi.write_text(json.dumps({"openapi": "3.1.0", "paths": {}}), encoding="utf-8")
    migration = migrations_dir / "0030_taf_preferences.py"
    migration.write_text('revision = "0030"\ndown_revision = "0029"\n', encoding="utf-8")
    auditor.audit(
        wheel,
        frontend,
        sbom,
        root / "release-manifest.json",
        source_sha="a" * 40,
        openapi=openapi,
        migration=migration,
        package_source=package_source,
        operator_source=operator_source,
        helper_source=helper_source,
        compatibility=compatibility,
    )
    return root


def _manifest(root: Path) -> dict[str, object]:
    return json.loads((root / "release-manifest.json").read_text(encoding="utf-8"))


def _write_manifest(root: Path, manifest: object) -> None:
    (root / "release-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _update_frontend_digest(root: Path, relative: str) -> None:
    path = root / "frontend" / relative
    manifest = _manifest(root)
    frontend = manifest["frontend"]
    assert isinstance(frontend, list)
    record = next(item for item in frontend if item["path"] == relative)
    record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    record["size"] = path.stat().st_size
    _write_manifest(root, manifest)


def _denied(verifier: ModuleType, root: Path, code: str) -> None:
    with pytest.raises(verifier.ReleaseArtifactError) as captured:
        verifier.verify(root)
    assert captured.value.code == code


def test_complete_artifact_is_verified(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)

    result = verifier.verify(root)

    assert result.files == 10
    assert result.frontend_files == 5
    assert result.wheel.name == "botnote_fictive-1.0.0-py3-none-any.whl"
    manifest = _manifest(root)
    assert manifest["schema_version"] == 3
    assert manifest["source"] == {"sha": "a" * 40}
    assert manifest["inventory"]["operator_modes"] == ["check", "apply"]
    assert manifest["inventory"]["wheel_python_members"] == [
        "app/__init__.py",
        "app/operational_sequence_reconciliation_v1.py",
        "app/operational_sequence_tool.py",
    ]
    assert manifest["migration"]["path"] == "migrations/0030_taf_preferences.py"
    assert manifest["operator_tool"]["path"] == "app/operational_sequence_tool.py"
    assert manifest["reconciliation_helper"]["path"] == (
        "app/operational_sequence_reconciliation_v1.py"
    )


@pytest.mark.parametrize(
    "relative",
    [
        "openapi/imtegrale.openapi.json",
        "migrations/0030_taf_preferences.py",
    ],
)
def test_missing_bound_provenance_file_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
    relative: str,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / relative).unlink()

    _denied(verifier, root, "ARTIFACT_INVENTORY_MISMATCH")


def test_invalid_source_sha_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    manifest = _manifest(root)
    manifest["source"]["sha"] = "not-a-source-sha"
    _write_manifest(root, manifest)

    _denied(verifier, root, "RELEASE_MANIFEST_SCHEMA_INVALID")


def test_wheel_python_inventory_must_match_the_audited_manifest(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    manifest = _manifest(root)
    manifest["inventory"]["wheel_python_members"].pop()
    _write_manifest(root, manifest)

    _denied(verifier, root, "WHEEL_INVENTORY_MISMATCH")


def test_missing_vite_manifest_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / "frontend/.vite/manifest.json").unlink()

    _denied(verifier, root, "ARTIFACT_INVENTORY_MISMATCH")


@pytest.mark.parametrize(
    ("relative", "expected_code"),
    [
        ("assets/app-fictive.js", "ARTIFACT_INVENTORY_MISMATCH"),
        ("assets/app-fictive.css", "ARTIFACT_INVENTORY_MISMATCH"),
    ],
)
def test_missing_frontend_file_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
    relative: str,
    expected_code: str,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / "frontend" / relative).unlink()

    _denied(verifier, root, expected_code)


def test_digest_mismatch_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    manifest = _manifest(root)
    manifest["sbom"]["sha256"] = "0" * 64
    _write_manifest(root, manifest)

    _denied(verifier, root, "ARTIFACT_DIGEST_MISMATCH")


def test_same_size_artifact_tampering_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    app = root / "frontend/assets/app-fictive.js"
    original = app.read_bytes()
    tampered = original.replace(b"true", b"null")
    assert tampered != original and len(tampered) == len(original)
    app.write_bytes(tampered)

    _denied(verifier, root, "ARTIFACT_DIGEST_MISMATCH")


def test_size_mismatch_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    manifest = _manifest(root)
    manifest["wheel"]["size"] += 1
    _write_manifest(root, manifest)

    _denied(verifier, root, "ARTIFACT_SIZE_MISMATCH")


def test_second_wheel_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    shutil.copyfile(
        root / "wheel/botnote_fictive-1.0.0-py3-none-any.whl",
        root / "wheel/extra_fictive-1.0.0-py3-none-any.whl",
    )

    _denied(verifier, root, "ARTIFACT_INVENTORY_MISMATCH")


def test_extra_frontend_file_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / "frontend/assets/uninventoried.js").write_text("export {};\n", encoding="utf-8")

    _denied(verifier, root, "ARTIFACT_INVENTORY_MISMATCH")


def test_hidden_file_outside_allowlist_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    hidden = root / "frontend/.cache"
    hidden.mkdir()
    (hidden / "state").write_text("synthetic\n", encoding="utf-8")

    _denied(verifier, root, "HIDDEN_FILE_NOT_ALLOWLISTED")


def test_hidden_env_file_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / ".env").write_text("SYNTHETIC_ONLY=true\n", encoding="utf-8")

    _denied(verifier, root, "HIDDEN_FILE_NOT_ALLOWLISTED")


def test_symlink_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    link = root / "frontend/assets/linked.js"
    try:
        os.symlink("app-fictive.js", link)
    except (NotImplementedError, OSError):
        pytest.skip("symbolic links are unavailable")

    _denied(verifier, root, "ARTIFACT_SYMLINK")


def test_hardlink_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    link = root / "frontend/assets/hardlinked.js"
    try:
        os.link(root / "frontend/assets/app-fictive.js", link)
    except (NotImplementedError, OSError):
        pytest.skip("hard links are unavailable")

    _denied(verifier, root, "ARTIFACT_HARDLINK")


def test_executable_artifact_file_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / "frontend/assets/app-fictive.js").chmod(0o755)

    _denied(verifier, root, "ARTIFACT_PERMISSIONS_INVALID")


@pytest.mark.parametrize(
    "target",
    [
        "../outside.js",
        "https://example.invalid/external.js",
    ],
)
def test_unsafe_vite_target_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
    target: str,
) -> None:
    root = _artifact(tmp_path, auditor)
    vite_path = root / "frontend/.vite/manifest.json"
    vite = json.loads(vite_path.read_text(encoding="utf-8"))
    vite["index.html"]["file"] = target
    vite_path.write_text(json.dumps(vite), encoding="utf-8")
    _update_frontend_digest(root, ".vite/manifest.json")

    _denied(verifier, root, "VITE_MANIFEST_REFERENCE_INVALID")


def test_invalid_vite_json_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    vite = root / "frontend/.vite/manifest.json"
    vite.write_text("{invalid", encoding="utf-8")
    _update_frontend_digest(root, ".vite/manifest.json")

    _denied(verifier, root, "VITE_MANIFEST_INVALID")


def test_vite_target_must_exist(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    vite_path = root / "frontend/.vite/manifest.json"
    vite = json.loads(vite_path.read_text(encoding="utf-8"))
    vite["index.html"]["file"] = "assets/missing-fictive.js"
    vite_path.write_text(json.dumps(vite), encoding="utf-8")
    _update_frontend_digest(root, ".vite/manifest.json")

    _denied(verifier, root, "VITE_MANIFEST_TARGET_INVALID")


def test_missing_sbom_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    (root / "imtegrale.cdx.json").unlink()

    _denied(verifier, root, "ARTIFACT_INVENTORY_MISMATCH")


def test_invalid_release_manifest_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    _write_manifest(root, [])

    _denied(verifier, root, "RELEASE_MANIFEST_SCHEMA_INVALID")


def test_detectable_synthetic_secret_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    root = _artifact(tmp_path, auditor)
    secret = "ghp" + "_" + "A" * 40
    app = root / "frontend/assets/app-fictive.js"
    app.write_text(f"export const syntheticCredential = {secret!r};\n", encoding="utf-8")
    _update_frontend_digest(root, "assets/app-fictive.js")

    _denied(verifier, root, "SECRET_SCAN_FAILED")


def test_fictional_forbidden_learning_marker_is_refused(
    tmp_path: Path,
    auditor: ModuleType,
    verifier: ModuleType,
) -> None:
    boundary = _load_script("check_content_boundary")
    root = _artifact(tmp_path, auditor)
    app = root / "frontend/assets/app-fictive.js"
    app.write_bytes(b"export const syntheticMarker = '" + boundary.ARTIFACT_SENTINELS[0] + b"';\n")
    _update_frontend_digest(root, "assets/app-fictive.js")

    _denied(verifier, root, "CONTENT_BOUNDARY_FAILED")


def test_ci_roundtrip_downloads_without_rebuilding_or_repairing() -> None:
    root = Path(__file__).resolve().parents[2]
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    roundtrip = workflow.split("\n  release-artifact-roundtrip:\n", maxsplit=1)[1]

    assert workflow.count("include-hidden-files: true") == 1
    assert "python scripts/verify_release_artifact.py artifacts" in workflow
    assert "actions/download-artifact@3e5f45b2cfb9172054b4087a40e8e0b5a5461e7c # v8.0.1" in roundtrip
    assert "name: imtegrale-${{ github.sha }}" in roundtrip
    assert "digest-mismatch: error" in roundtrip
    assert "python scripts/verify_release_artifact.py downloaded-artifact" in roundtrip
    assert "downloaded-artifact/frontend/.vite/manifest.json" in roundtrip
    assert "python scripts/smoke_release.py" in roundtrip
    for forbidden in ("pnpm build", "pip wheel", "cp ", "manifest.json artifacts"):
        assert forbidden not in roundtrip


def test_ci_release_build_removes_stale_build_and_audits_source_inventory() -> None:
    root = Path(__file__).resolve().parents[2]
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    release = workflow.split("\n  release-artifact:\n", maxsplit=1)[1].split(
        "\n  release-artifact-roundtrip:\n",
        maxsplit=1,
    )[0]

    assert "rm -rf -- build" in release
    assert "test ! -e build" in release
    assert "--package-source backend/app" in release
    assert release.index("rm -rf -- build") < release.index("pip wheel --no-deps")


def test_ci_pnpm_setup_matches_project_toolchain_and_keeps_node_22() -> None:
    root = Path(__file__).resolve().parents[2]
    package = json.loads((root / "frontend/package.json").read_text())
    workflow = (root / ".github/workflows/ci.yml").read_text()
    versions = re.findall(r"uses: pnpm/action-setup@[^\n]+\n\s+with:\n\s+version: ([^\n]+)", workflow)
    assert versions and len(versions) == workflow.count("uses: pnpm/action-setup@")
    assert all(f"pnpm@{version}" == package["packageManager"] for version in versions)
    assert all(version == package["engines"]["pnpm"] for version in versions)
    assert workflow.count('node-version: "22"') == len(versions)


@pytest.fixture
def compatible_release(tmp_path: Path, auditor: ModuleType) -> tuple[Path, Path]:
    runtime = tmp_path / "runtime"
    (runtime / "bin").mkdir(parents=True)
    (runtime / "lib").mkdir()
    (runtime / "bin/python").write_bytes(b"synthetic interpreter; never execute\n")
    (runtime / "bin/python").chmod(0o755)
    (runtime / "requirements.lock").write_bytes(b"synthetic-dependency==1.0\n")
    (runtime / "lib/dependency.bin").write_bytes(b"synthetic dependency bytes\n")
    contract = {
        "runtime": [
            auditor._digest(path, manifest_path=path.relative_to(runtime).as_posix())
            for path in sorted(runtime.rglob("*")) if path.is_file()
        ],
        "schemas": {"compatible": ["0029"], "upgrade_required": ["0028"], "incompatible": ["0030"]},
    }
    return _artifact(tmp_path, auditor, compatibility=contract), runtime


def test_valid_runtime_schema_and_manifest_v4(compatible_release, verifier) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    result = verifier.verify_compatibility(root, runtime_root=runtime, schema_revision="0029")
    assert result.manifest.compatibility is not None
    assert result.files == 10
    assert _manifest(root)["schema_version"] == 4
    # Integrity-only verification stays available for v4 too.
    assert verifier.verify(root).manifest == result.manifest


def test_legacy_integrity_does_not_imply_compatibility(tmp_path, auditor, verifier) -> None:  # noqa: ANN001
    root = _artifact(tmp_path, auditor)
    assert verifier.verify(root).manifest.compatibility is None
    with pytest.raises(verifier.ReleaseArtifactError, match="^COMPATIBILITY_REQUIRED$"):
        verifier.verify_compatibility(root, runtime_root=None, schema_revision="0029")


@pytest.mark.parametrize("relative", ["bin/python", "lib/dependency.bin", "requirements.lock"])
def test_runtime_identity_mismatch(compatible_release, verifier, relative) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    path = runtime / relative
    payload = path.read_bytes()
    path.write_bytes(bytes([payload[0] ^ 1]) + payload[1:])
    with pytest.raises(verifier.ReleaseArtifactError, match="^ARTIFACT_DIGEST_MISMATCH$"):
        verifier.verify_compatibility(root, runtime_root=runtime, schema_revision="0029")


@pytest.mark.parametrize("evidence", ["absent", "missing", "extra", "nonexecutable", "symlink"])
def test_unverifiable_runtime_refused(compatible_release, verifier, evidence) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    code = "RUNTIME_INVENTORY_MISMATCH"
    if evidence == "absent":
        runtime = None
        code = "RUNTIME_EVIDENCE_REQUIRED"
    elif evidence == "missing":
        (runtime / "lib/dependency.bin").unlink()
    elif evidence == "extra":
        (runtime / "extra").write_bytes(b"unbound")
    elif evidence == "nonexecutable":
        (runtime / "bin/python").chmod(0o644)
        code = "RUNTIME_EXECUTABLE_REQUIRED"
    else:
        (runtime / "lib/dependency.bin").unlink()
        (runtime / "lib/dependency.bin").symlink_to("../requirements.lock")
        code = "ARTIFACT_SYMLINK"
    with pytest.raises(verifier.ReleaseArtifactError, match=f"^{code}$"):
        verifier.verify_compatibility(root, runtime_root=runtime, schema_revision="0029")


@pytest.mark.parametrize(
    ("revision", "status"),
    [("0029", "compatible"), ("0028", "upgrade_required"), ("0030", "incompatible"),
     (None, "unknown"), ("unobserved", "unknown"), ("00290", "unknown"), ([], "unknown")],
)
def test_schema_classification_and_activation_gate(compatible_release, verifier, revision, status) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    contract = verifier.verify(root).manifest.compatibility
    assert verifier.schema_status(contract, revision) == status
    if status == "compatible":
        verifier.verify_compatibility(root, runtime_root=runtime, schema_revision=revision)
    else:
        with pytest.raises(verifier.ReleaseArtifactError, match=f"^SCHEMA_{status.upper()}$"):
            verifier.verify_compatibility(root, runtime_root=runtime, schema_revision=revision)


def test_schema_fixture_uses_known_graph_identities() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    graph = ScriptDirectory.from_config(Config(Path(__file__).resolve().parents[2] / "alembic.ini"))
    assert graph.get_revision("0030").down_revision == "0029"
    assert graph.get_revision("0029").down_revision == "0028"
    # Graph ancestry establishes identity only, never the declared compatibility sets.


@pytest.mark.parametrize("revision", ["0029", "0030", None])
def test_rollback_requires_previous_schema_compatibility(
    compatible_release, tmp_path, verifier, revision,  # noqa: ANN001
) -> None:
    candidate, runtime = compatible_release
    previous = tmp_path / "previous"
    shutil.copytree(candidate, previous)
    manifest = _manifest(previous)
    manifest["source"]["sha"] = "b" * 40
    _write_manifest(previous, manifest)
    candidate_manifest = _manifest(candidate)
    candidate_manifest["compatibility"]["schemas"] = {
        "compatible": ["0029", "0030"], "upgrade_required": [], "incompatible": [],
    }
    _write_manifest(candidate, candidate_manifest)
    if revision == "0029":
        result = verifier.verify_rollback(
            candidate, previous, runtime_root=runtime, previous_runtime_root=runtime,
            schema_revision=revision,
        )
        assert result.manifest.source_sha == "b" * 40
    else:
        code = "SCHEMA_INCOMPATIBLE" if revision == "0030" else "SCHEMA_UNKNOWN"
        with pytest.raises(verifier.ReleaseArtifactError, match=f"^{code}$"):
            verifier.verify_rollback(
                candidate, previous, runtime_root=runtime, previous_runtime_root=runtime,
                schema_revision=revision,
            )


@pytest.mark.parametrize("evidence", ["missing", "different"])
def test_previous_runtime_must_be_verified_for_rollback(
    compatible_release, tmp_path, verifier, evidence,  # noqa: ANN001
) -> None:
    candidate, runtime = compatible_release
    previous = tmp_path / "previous"
    shutil.copytree(candidate, previous)
    previous_runtime = None
    code = "RUNTIME_EVIDENCE_REQUIRED"
    if evidence == "different":
        previous_runtime = tmp_path / "previous-runtime"
        shutil.copytree(runtime, previous_runtime)
        path = previous_runtime / "bin/python"
        path.write_bytes(path.read_bytes().replace(b"synthetic", b"different"))
        code = "ARTIFACT_DIGEST_MISMATCH"
    with pytest.raises(verifier.ReleaseArtifactError, match=f"^{code}$"):
        verifier.verify_rollback(
            candidate, previous, runtime_root=runtime, previous_runtime_root=previous_runtime,
            schema_revision="0029",
        )


@pytest.mark.parametrize("mutation", [
    "missing_runtime", "empty_runtime", "duplicate_path", "bad_digest", "missing_interpreter",
    "missing_schemas", "overlap", "duplicate_revision", "bad_revision", "empty_compatible", "unknown_field",
    "missing_contract", "empty_interpreter", "path_alias",
])
def test_malformed_compatibility_refused(compatible_release, verifier, mutation) -> None:  # noqa: ANN001
    root, _ = compatible_release
    manifest = _manifest(root)
    contract = manifest["compatibility"]
    if mutation == "missing_runtime":
        del contract["runtime"]
    elif mutation == "empty_runtime":
        contract["runtime"] = []
    elif mutation == "duplicate_path":
        contract["runtime"].append(contract["runtime"][0])
    elif mutation == "bad_digest":
        contract["runtime"][0]["sha256"] = "invalid"
    elif mutation == "missing_interpreter":
        contract["runtime"] = [item for item in contract["runtime"] if item["path"] != "bin/python"]
    elif mutation == "missing_schemas":
        del contract["schemas"]
    elif mutation == "overlap":
        contract["schemas"]["compatible"].append("0030")
    elif mutation == "duplicate_revision":
        contract["schemas"]["compatible"].append("0029")
    elif mutation == "bad_revision":
        contract["schemas"]["compatible"] = [29]
    elif mutation == "empty_compatible":
        contract["schemas"]["compatible"] = []
    elif mutation == "missing_contract":
        del manifest["compatibility"]
    elif mutation == "empty_interpreter":
        next(item for item in contract["runtime"] if item["path"] == "bin/python")["size"] = 0
    elif mutation == "path_alias":
        next(item for item in contract["runtime"] if item["path"] == "bin/python")["path"] = "bin/./python"
    else:
        contract["auto_approve"] = True
    _write_manifest(root, manifest)
    code = (
        "RELEASE_MANIFEST_SCHEMA_INVALID"
        if mutation in {"bad_digest", "missing_contract"} else "COMPATIBILITY_INVALID"
    )
    _denied(verifier, root, code)


def test_duplicate_compatibility_json_key_refused(compatible_release, verifier) -> None:  # noqa: ANN001
    root, _ = compatible_release
    path = root / "release-manifest.json"
    path.write_text(path.read_text().replace('"compatibility": {', '"compatibility": {}, "compatibility": {'))
    _denied(verifier, root, "RELEASE_MANIFEST_INVALID")


@pytest.mark.parametrize("revision", ["0029", "0030", None])
def test_compatibility_cli(compatible_release, verifier, monkeypatch, capsys, revision) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    arguments = [
        "verify_release_artifact.py", str(root), "--check-compatibility", "--runtime-root", str(runtime),
    ]
    if revision is not None:
        arguments.extend(["--schema-revision", revision])
    monkeypatch.setattr(sys, "argv", arguments)
    assert verifier.main() == (0 if revision == "0029" else 1)
    captured = capsys.readouterr()
    if revision == "0029":
        assert captured.out.startswith("release-compatibility: ok")
    else:
        assert "SCHEMA_" in captured.err


def test_cli_cannot_silently_ignore_compatibility_inputs(verifier, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(sys, "argv", ["verify_release_artifact.py", "unused", "--schema-revision", "0029"])
    with pytest.raises(SystemExit) as captured:
        verifier.main()
    assert captured.value.code == 2


def test_auditor_refuses_malformed_contract(tmp_path, auditor) -> None:  # noqa: ANN001
    with pytest.raises(ValueError, match="^COMPATIBILITY_INVALID$"):
        _artifact(tmp_path, auditor, compatibility={})
    assert not (tmp_path / "artifact/release-manifest.json").exists()


def test_compatibility_still_checks_artifact_integrity(compatible_release, verifier) -> None:  # noqa: ANN001
    root, runtime = compatible_release
    (root / "frontend/assets/app-fictive.js").write_bytes(b"tampered")
    with pytest.raises(verifier.ReleaseArtifactError, match="^ARTIFACT_SIZE_MISMATCH$"):
        verifier.verify_compatibility(root, runtime_root=runtime, schema_revision="0029")


@pytest.mark.parametrize(
    ("case", "classification", "reason"),
    [
        ("legacy", "INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN", "COMPATIBILITY_REQUIRED"),
        ("tamper", "INTEGRITY_INVALID", "ARTIFACT_DIGEST_MISMATCH"),
        ("incompatible", "COMPATIBILITY_REJECTED", "SCHEMA_INCOMPATIBLE"),
        ("upgrade", "COMPATIBILITY_REJECTED", "SCHEMA_UPGRADE_REQUIRED"),
        ("runtime_mismatch", "COMPATIBILITY_REJECTED", "ARTIFACT_DIGEST_MISMATCH"),
        ("unknown", "INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN", "SCHEMA_UNKNOWN"),
        ("missing_runtime", "INTEGRITY_VALID_BUT_COMPATIBILITY_UNPROVEN", "RUNTIME_EVIDENCE_REQUIRED"),
        ("offline", "OFFLINE_COMPATIBILITY_VERIFIED", "OFFLINE_CHECKS_PASSED"),
    ],
)
def test_preparation_report_is_read_only_and_never_authorizes_activation(
    compatible_release, verifier, monkeypatch, capsys, case, classification, reason,  # noqa: ANN001
) -> None:
    root, runtime = compatible_release
    revision = "0029"  # Existing synthetic contract, not current application qualification.
    if case == "legacy":
        manifest = _manifest(root)
        manifest["schema_version"] = 3
        del manifest["compatibility"]
        _write_manifest(root, manifest)
    elif case in {"tamper", "runtime_mismatch"}:
        path = root / "frontend/assets/app-fictive.js" if case == "tamper" else runtime / "bin/python"
        original = path.read_bytes()
        path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    elif case == "incompatible":
        revision = "0030"
    elif case == "upgrade":
        revision = "0028"
    elif case == "unknown":
        revision = None
    arguments = ["verify_release_artifact.py", str(root), "--qualification-report"]
    if case != "missing_runtime":
        arguments.extend(["--runtime-root", str(runtime)])
    if revision is not None:
        arguments.extend(["--schema-revision", revision])
    before = {
        path: (path.read_bytes(), path.stat().st_mode)
        for directory in (root, runtime) for path in directory.rglob("*") if path.is_file()
    }
    monkeypatch.setattr(sys, "argv", arguments)
    assert verifier.main() == (0 if case == "offline" else 1)
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "classification": classification,
        "reason": reason,
        "automatic_activation_authorized": False,
        "linux_lifecycle_certified": False,
        "artifact_provenance_verified": False,
    }
    after = {
        path: (path.read_bytes(), path.stat().st_mode)
        for directory in (root, runtime) for path in directory.rglob("*") if path.is_file()
    }
    assert after == before

"""Validate the standalone custom-integration project files."""

from __future__ import annotations

import ast
import json
import re
import struct
from pathlib import Path
from typing import Any

import yaml
from homeassistant.helpers.selector import selector as selector_factory

from custom_components.stirling_pdf.const import SERVICES
from custom_components.stirling_pdf.operations import OPERATIONS
from custom_components.stirling_pdf.tools import ha_field_name, tool_schema

ROOT = Path(__file__).resolve().parents[3]
INTEGRATION = ROOT / "custom_components" / "stirling_pdf"
WORKFLOWS = ROOT / ".github" / "workflows"


def _png_dimensions_and_color_type(path: Path) -> tuple[int, int, int]:
    """Return the dimensions and PNG color type from the IHDR chunk."""
    content = path.read_bytes()
    assert content.startswith(b"\x89PNG\r\n\x1a\n")
    assert content[12:16] == b"IHDR"
    width, height = struct.unpack(">II", content[16:24])
    return width, height, content[25]


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _nested_keys(value: Any, prefix: str = "") -> set[str]:
    if not isinstance(value, dict):
        return {prefix}
    return {
        key
        for name, child in value.items()
        for key in _nested_keys(child, f"{prefix}.{name}" if prefix else name)
    }


def test_manifest_is_loadable_as_custom_integration() -> None:
    manifest = _load_json(INTEGRATION / "manifest.json")
    assert manifest["domain"] == "stirling_pdf"
    assert manifest["categories"] == ["productivity_information.documents_photos"]
    assert manifest["config_flow"] is True
    assert manifest["connectivity"] == ["network"]
    assert manifest["single_config_entry"] is False
    assert manifest["requirements"] == []
    assert manifest["codeowners"] == ["@mojelumi0"]
    assert manifest["documentation"].startswith("https://github.com/")
    assert manifest["issue_tracker"].endswith("/issues")


def test_service_and_translation_keys_match() -> None:
    services = yaml.safe_load(
        (INTEGRATION / "services.yaml").read_text(encoding="utf-8")
    )
    strings = _load_json(INTEGRATION / "strings.json")
    english = _load_json(INTEGRATION / "translations" / "en.json")
    german = _load_json(INTEGRATION / "translations" / "de.json")

    assert set(services) == set(SERVICES)
    assert set(strings["services"]) == set(services)
    assert set(english["services"]) == set(services)
    assert set(german["services"]) == set(services)
    for service, description in services.items():
        field_keys = set(description["fields"])
        assert re.fullmatch(r"[a-z0-9]+(?:[_-][a-z0-9]+)*", service), service
        for key in field_keys:
            assert re.fullmatch(r"[a-z0-9]+(?:[_-][a-z0-9]+)*", key), (service, key)
        assert set(strings["services"][service]["fields"]) == field_keys
        assert set(english["services"][service]["fields"]) == field_keys
        assert set(german["services"][service]["fields"]) == field_keys


def test_translation_structures_match() -> None:
    strings = _load_json(INTEGRATION / "strings.json")
    english = _load_json(INTEGRATION / "translations" / "en.json")
    german = _load_json(INTEGRATION / "translations" / "de.json")

    assert strings == english
    assert _nested_keys(english) == _nested_keys(german)


def test_action_selectors_accept_their_documented_defaults() -> None:
    services = yaml.safe_load((INTEGRATION / "services.yaml").read_text("utf-8"))
    for service in services.values():
        for field in service["fields"].values():
            selector = selector_factory(field["selector"])
            if "default" in field:
                selector(field["default"])


def test_catalog_public_fields_are_unique_and_match_service_schemas() -> None:
    services = yaml.safe_load((INTEGRATION / "services.yaml").read_text("utf-8"))
    for name, operation in OPERATIONS.items():
        public_names = [
            ha_field_name(api_name)
            for api_name in [*operation["fields"], *operation["files"]]
        ]
        reserved = {
            "config_entry_id",
            "output_path",
            "overwrite",
            "file_path",
            "file_paths",
        }
        assert len(public_names) == len(set(public_names)), name
        assert not (reserved & set(public_names)), name
        schema_keys = {key.schema for key in tool_schema(operation).schema}
        assert schema_keys == set(services[name]["fields"]), name


def test_marketplace_keeps_setup_and_safety_guidance_visible() -> None:
    readme = (ROOT / "README.md").read_text("utf-8")
    visible = re.sub(
        r"<!-- ha-marketplace:exclude-start -->.*?<!-- ha-marketplace:exclude-end -->",
        "",
        readme,
        flags=re.DOTALL,
    )
    assert "ha-marketplace:" not in visible
    assert "## Installation" in readme and "## Installation" not in visible
    assert "img.shields.io" not in visible
    for text in (
        "## Connect to your server",
        "## Available actions",
        "stirling_pdf.redact",
    ):
        assert text in visible


def test_hacs_manifest_is_valid() -> None:
    hacs = _load_json(ROOT / "hacs.json")

    assert hacs == {
        "name": "Stirling PDF",
        "homeassistant": "2026.9.0",
    }


def test_brand_icons_have_supported_sizes_and_transparency() -> None:
    """Validate the local Home Assistant and HACS brand assets."""
    brand = INTEGRATION / "brand"

    for filename, expected_size in (("icon.png", 256), ("icon@2x.png", 512)):
        width, height, color_type = _png_dimensions_and_color_type(brand / filename)
        assert (width, height) == (expected_size, expected_size)
        assert color_type in {4, 6}


def test_integration_package_contains_runtime_files() -> None:
    """Ensure source archives contain every runtime file required by HACS."""
    expected_files = {
        "__init__.py",
        "api.py",
        "binary_sensor.py",
        "config_flow.py",
        "const.py",
        "coordinator.py",
        "diagnostics.py",
        "entity.py",
        "manifest.json",
        "sensor.py",
        "metrics.py",
        "operations.py",
        "tools.py",
        "services.yaml",
        "strings.json",
        "brand/icon.png",
        "brand/icon@2x.png",
        "translations/de.json",
        "translations/en.json",
    }

    for relative_path in expected_files:
        assert (INTEGRATION / relative_path).is_file()


def test_github_validation_workflows_exist() -> None:
    workflow_names = {
        "tests.yml",
        "hassfest.yml",
        "validate.yaml",
        "release-version-check.yml",
        "server-tests.yml",
    }

    for name in workflow_names:
        workflow = (WORKFLOWS / name).read_text(encoding="utf-8")
        parsed = yaml.safe_load(workflow)
        assert isinstance(parsed, dict)
        assert "jobs" in parsed

    tests_workflow = (WORKFLOWS / "tests.yml").read_text(encoding="utf-8")
    assert 'python-version: "3.14"' in tests_workflow
    assert "python -m pytest" in tests_workflow
    assert "--cov=custom_components/stirling_pdf" in tests_workflow
    assert "--cov-fail-under=95" in tests_workflow
    assert "--cov-report=json:coverage.json" in tests_workflow
    assert "python scripts/check_coverage.py coverage.json" in tests_workflow
    assert (ROOT / "scripts" / "check_coverage.py").is_file()
    assert "ruff check" in tests_workflow
    assert "ruff format --check" in tests_workflow

    hassfest_workflow = (WORKFLOWS / "hassfest.yml").read_text(encoding="utf-8")
    assert "home-assistant/actions/hassfest@master" in hassfest_workflow

    hacs_workflow = (WORKFLOWS / "validate.yaml").read_text(encoding="utf-8")
    assert "hacs/action@main" in hacs_workflow
    assert "category: integration" in hacs_workflow

    release_version_workflow = (WORKFLOWS / "release-version-check.yml").read_text(
        encoding="utf-8"
    )
    assert "github.event.release.tag_name" in release_version_workflow
    assert "custom_components/stirling_pdf/manifest.json" in release_version_workflow


def test_automatic_ha_matrix_keeps_dependency_and_coverage_checks() -> None:
    """Use a matching test package per Core version, without dependency overrides."""
    workflow = (WORKFLOWS / "tests.yml").read_text(encoding="utf-8")
    parsed = yaml.safe_load(workflow)
    # PyYAML's YAML 1.1 loader treats the unquoted workflow key `on` as True.
    triggers = parsed.get("on", parsed.get(True))
    assert {"push", "pull_request", "workflow_dispatch"} <= set(triggers)
    job = parsed["jobs"]["compatibility"]
    assert job["strategy"]["matrix"]["include"] == [
        {"homeassistant": "2026.9.0", "requirements": "requirements-dev-min.txt"},
        {"homeassistant": "2026.10.2", "requirements": "requirements-dev-2026-10.txt"},
        {"homeassistant": "2026.11.2", "requirements": "requirements-dev-2026-11.txt"},
        {"homeassistant": "2026.12.2", "requirements": "requirements-dev.txt"},
    ]
    for row in job["strategy"]["matrix"]["include"]:
        requirements = (ROOT / row["requirements"]).read_text("utf-8")
        assert "-r requirements-dev-common.txt" in requirements
        if row["homeassistant"] in {"2026.11.2", "2026.12.2"}:
            assert f"pytest-homeassistant=={row['homeassistant']}" in requirements
            assert "pytest-homeassistant-custom-component" not in requirements
        else:
            assert "pytest-homeassistant-custom-component==" in requirements
            assert "pytest-homeassistant==" not in requirements
    assert not (WORKFLOWS / "ha-2026-11.yml").exists()
    assert "continue-on-error" not in job
    commands = "\n".join(step.get("run", "") for step in job["steps"])
    assert "${{ matrix.requirements }}" in commands
    assert 'importlib.metadata.version("homeassistant")' in commands
    assert "python -m pip check" in commands
    assert "--no-deps" not in commands
    assert "--override" not in commands
    assert "--cov-fail-under=95" in commands
    assert "python scripts/check_coverage.py coverage.json" in commands
    assert all("continue-on-error" not in step for step in job["steps"])
    assert parsed["jobs"]["pytest"]["name"] == "pytest"
    assert parsed["jobs"]["pytest"]["needs"] == "compatibility"


def test_server_matrix_pins_all_versions_and_login_modes() -> None:
    """A green old-server job is not compatibility evidence for the new release."""
    workflow = yaml.safe_load((WORKFLOWS / "server-tests.yml").read_text("utf-8"))
    job = workflow["jobs"]["server"]
    matrix = job["strategy"]["matrix"]
    assert matrix["version"] == ["3.2.2", "3.3.0", "3.4.0", "3.5.0", "3.6.1"]
    assert matrix["login"] == ["true", "false"]
    images = {row["version"]: row["image"] for row in matrix["include"]}
    assert set(images) == set(matrix["version"])
    for version, image in images.items():
        assert re.fullmatch(
            r"stirlingtools/stirling-pdf:"
            + re.escape(version)
            + r"@sha256:[a-f0-9]{64}",
            image,
        )
    assert images["3.2.2"].endswith(
        "c6872dd056b0046a14c5de1e9970283e7f1e1ff685bb08090c6b37a231127d31"
    )
    assert images["3.6.1"].endswith(
        "50d14668b3354152f5f8ed50be3daef98225cf6266a9531c131f15f580281055"
    )
    assert job["services"]["stirling"]["image"] == "${{ matrix.image }}"
    assert images["3.4.0"].endswith(
        "972ffc10fbd63a9e7178253a49050c7658e0d4e03b2701005c3e12e210d2e068"
    )
    assert images["3.5.0"].endswith(
        "f5a38801f2dd551c26d0089ee3ea48d86a565e3adb414cb31e974bc9562cb48a"
    )
    step = next(step for step in job["steps"] if "tests_live" in step.get("run", ""))
    assert step["env"]["STIRLING_PDF_EXPECTED_VERSION"] == "${{ matrix.version }}"
    assert "continue-on-error" not in job


def test_330_contract_metadata_and_converter_defaults_are_explicit() -> None:
    assert OPERATIONS["replace_text"]["removed_in"] == [3, 3, 0]
    newer = {
        name
        for name, operation in OPERATIONS.items()
        if "office_convert_since" in operation
    }
    assert newer == {
        "pdf_to_pdfa",
        "pdf_to_xml",
        "html_to_pdf",
        "markdown_to_pdf",
        "pdf_to_html",
        "pdf_to_markdown",
        "eml_to_pdf",
        "ebook_to_pdf",
        "pdf_to_epub",
    }
    services = yaml.safe_load((INTEGRATION / "services.yaml").read_text("utf-8"))
    converters = 0
    for name, operation in OPERATIONS.items():
        field = operation["fields"].get("useStirlingOfficeConvert")
        if field is not None:
            converters += 1
            assert field["default"] is False
            assert (
                services[name]["fields"]["use_stirling_office_convert"]["default"]
                is False
            )
        if name in newer:
            assert operation["office_convert_since"] == [3, 3, 0]
    assert converters == 14


def test_340_contract_fields_do_not_change_existing_defaults() -> None:
    for name in ("pdf_to_vector", "vector_to_pdf"):
        assert OPERATIONS[name]["removed_in"] == [3, 4, 0]
    metadata = OPERATIONS["metadata"]["fields"]
    assert metadata["deleteAll"]["default"] is False
    assert metadata["keepOmitted"]["since"] == [3, 4, 0]
    assert "default" not in metadata["keepOmitted"]
    scale = OPERATIONS["scale_pages"]["fields"]
    assert scale["pageSize"]["default"] == "KEEP"
    assert scale["pageSize"]["enum_since"] == {"CUSTOM": [3, 4, 0]}
    for name in ("customWidth", "customHeight", "customUnit"):
        assert scale[name]["since"] == [3, 4, 0]
        assert "default" not in scale[name]


def test_350_contracts_keep_legacy_fields_and_formats_version_restricted() -> None:
    word = OPERATIONS["pdf_to_word"]
    assert word["fields"]["outputFormat"]["enum_removed_in"] == {"doc": [3, 5, 0]}
    assert word["suffixes_removed_in"] == {".doc": [3, 5, 0]}
    assert word["fields"]["outputFormat"]["enum"] == ["doc", "docx", "odt"]
    assert ".doc" in OPERATIONS["file_to_pdf"]["inputExtensions"]
    assert OPERATIONS["html_to_pdf"]["fields"]["zoom"]["limits_since"] == {
        "version": [3, 5, 0],
        "minimum": 0.1,
        "maximum": 8,
    }
    for operation in OPERATIONS.values():
        if "useStirlingOfficeConvert" in operation["fields"]:
            assert operation["office_convert_until"] == [3, 5, 0]
            assert operation["fields"]["useStirlingOfficeConvert"]["default"] is False


def test_config_forms_always_supply_an_explicit_step_id() -> None:
    """Keep setup, reconfigure, reauth and options compatible with new HA flows."""
    tree = ast.parse((INTEGRATION / "config_flow.py").read_text(encoding="utf-8"))
    forms = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr
        in {
            "async_show_form",
            "async_show_menu",
            "async_show_progress",
            "async_external_step",
        }
    ]
    assert forms
    for form in forms:
        assert any(keyword.arg == "step_id" for keyword in form.keywords)


def test_marketplace_documentation_preserves_older_ha_support() -> None:
    """Document migration without implying catalog acceptance or newer minimum HA."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Settings > Marketplace" in readme
    assert "hacs_repository/?owner=mojelumi0" in readme
    assert "### HACS (Home Assistant before 2026.11)" in readme
    assert "marketplace/#coming-from-hacs" in readme
    bug_report = yaml.safe_load(
        (ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text("utf-8")
    )
    installation = next(
        item for item in bug_report["body"] if item.get("id") == "installation"
    )
    assert installation["attributes"]["options"][:2] == [
        "Marketplace (Home Assistant 2026.11 or newer)",
        "HACS (Home Assistant before 2026.11)",
    ]


def test_issue_chooser_allows_blank_issues() -> None:
    config = ROOT / ".github" / "ISSUE_TEMPLATE" / "config.yml"
    parsed = yaml.safe_load(config.read_text(encoding="utf-8"))

    assert parsed["blank_issues_enabled"] is True


def test_community_health_files_exist() -> None:
    for filename in ("bug_report.yml", "feature_request.yml", "config.yml"):
        path = ROOT / ".github" / "ISSUE_TEMPLATE" / filename
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict)

    assert "Local checks" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "Reporting a vulnerability" in (ROOT / "SECURITY.md").read_text(
        encoding="utf-8"
    )

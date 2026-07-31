from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from jsonschema import Draft4Validator
from jsonschema.validators import validator_for
from ruamel.yaml import YAML


PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_SCHEMA_URL = (
    "https://raw.githubusercontent.com/compose-spec/"
    "compose-spec/main/schema/compose-spec.json"
)
RENDER_SCHEMA_URL = "https://render.com/schema/render.yaml.json"
VERCEL_SCHEMA_URL = "https://openapi.vercel.sh/vercel.json"
COMPOSE_FILENAMES = (
    "docker-compose.yml",
    "docker-compose.production.yml",
)


def fetch_schema(url: str) -> dict:
    request = Request(
        url,
        headers={"User-Agent": "ResumeForge-CI/1.0"},
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def report_errors(filename: str, errors) -> None:
    errors = sorted(
        errors,
        key=lambda error: [str(value) for value in error.absolute_path],
    )
    if not errors:
        print(f"{filename}: ok")
        return
    for error in errors:
        path = "/".join(str(value) for value in error.absolute_path) or "/"
        print(f"{filename}:{path}: {error.message}", file=sys.stderr)
    raise SystemExit(1)


def validate_render() -> None:
    schema = fetch_schema(RENDER_SCHEMA_URL)
    blueprint = YAML(typ="safe").load(
        (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    )
    validator_class = validator_for(schema)
    validator_class.check_schema(schema)
    report_errors(
        "render.yaml",
        validator_class(schema).iter_errors(blueprint),
    )


def validate_compose() -> None:
    schema = fetch_schema(COMPOSE_SCHEMA_URL)
    validator_class = validator_for(schema)
    validator_class.check_schema(schema)
    for filename in COMPOSE_FILENAMES:
        configuration = YAML(typ="safe").load(
            (PROJECT_ROOT / filename).read_text(encoding="utf-8")
        )
        report_errors(
            filename,
            validator_class(schema).iter_errors(configuration),
        )


def validate_vercel() -> None:
    schema = fetch_schema(VERCEL_SCHEMA_URL)
    configuration = json.loads(
        (PROJECT_ROOT / "vercel.json").read_text(encoding="utf-8")
    )
    # Vercel currently declares Draft 4 but uses a numeric exclusiveMinimum
    # (Draft 6 syntax) inside an unrelated experimental-services branch. A
    # whole-schema meta-validation therefore fails in general-purpose tools.
    # Validating our instance directly under the schema's declared Draft 4
    # semantics still checks every field ResumeForge actually supplies.
    report_errors(
        "vercel.json",
        Draft4Validator(schema).iter_errors(configuration),
    )


def main() -> None:
    validate_vercel()
    validate_render()
    validate_compose()


if __name__ == "__main__":
    main()

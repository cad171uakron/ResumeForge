from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.evaluation import DEFAULT_CORPUS_PATH, evaluate_resume  # noqa: E402


FIXTURE_PATH = (
    PROJECT_ROOT
    / "backend"
    / "tests"
    / "fixtures"
    / "resumes"
    / "alex_morgan_resume.json"
)
EXPECTED_ROLE_COUNT = 10
REQUIRED_TEXT = (
    "Alex Morgan",
    "Skills",
    "Experience",
    "Education",
)


def build_source_docx(specification: dict, destination: Path) -> None:
    document = Document()
    document.core_properties.title = "Synthetic ResumeForge visual smoke fixture"
    document.core_properties.author = "ResumeForge CI"

    for section in specification["sections"]:
        heading = section["heading"]
        paragraphs = section["paragraphs"]
        normalized_heading = heading.casefold()
        if normalized_heading in {"contact", "contact information"}:
            for index, value in enumerate(paragraphs):
                paragraph = document.add_paragraph(value)
                if index == 0:
                    paragraph.style = document.styles["Title"]
            continue

        document.add_heading(heading, level=1)
        for index, value in enumerate(paragraphs):
            is_bullet = (
                "experience" in normalized_heading and " | " not in value
            ) or ("project" in normalized_heading and index > 0)
            document.add_paragraph(
                value,
                style="List Bullet" if is_bullet else None,
            )
    document.save(destination)


def require_executable(*names: str) -> str:
    for name in names:
        executable = shutil.which(name)
        if executable:
            return executable
    raise RuntimeError(
        f"Required render executable is unavailable: {', '.join(names)}"
    )


def run(
    command: list[str],
    *,
    timeout: int = 180,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def assert_required_text(text: str, *, artifact: Path) -> None:
    for expected in REQUIRED_TEXT:
        if expected.casefold() not in text.casefold():
            raise AssertionError(
                f"{artifact.name} is missing required synthetic text: {expected}"
            )


def pdf_page_count(pdfinfo_output: str, *, artifact: Path) -> int:
    match = re.search(r"^Pages:\s*(\d+)\s*$", pdfinfo_output, re.MULTILINE)
    if match is None:
        raise AssertionError(f"pdfinfo did not report pages for {artifact.name}.")
    pages = int(match.group(1))
    if not 1 <= pages <= 2:
        raise AssertionError(
            f"{artifact.name} unexpectedly rendered to {pages} pages."
        )
    return pages


def relative_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate, render, and inspect all ten synthetic ResumeForge "
            "evaluation DOCX outputs."
        )
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / ".artifacts" / "docx-smoke",
    )
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    document_dir = output_dir / "documents"
    render_dir = output_dir / "renders"
    preview_dir = output_dir / "previews"
    summary_dir = output_dir / "summaries"
    for directory in (
        output_dir,
        document_dir,
        render_dir,
        preview_dir,
        summary_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    for stale_result in (
        output_dir / "evaluation-report.json",
        output_dir / "smoke-result.json",
    ):
        stale_result.unlink(missing_ok=True)

    specification = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    source_path = output_dir / "synthetic-alex-master-resume.docx"
    build_source_docx(specification, source_path)

    evaluation_report = evaluate_resume(
        source_path,
        corpus_path=DEFAULT_CORPUS_PATH,
        docx_output_dir=document_dir,
    )
    role_reports = evaluation_report["roles"]
    if len(role_reports) != EXPECTED_ROLE_COUNT:
        raise AssertionError(
            f"Expected {EXPECTED_ROLE_COUNT} evaluation roles; "
            f"received {len(role_reports)}."
        )

    editable_details: dict[str, dict[str, int | str]] = {}
    document_paths: list[Path] = []
    for role_report in role_reports:
        slug = role_report["slug"]
        document_path = document_dir / f"{slug}.docx"
        if not document_path.is_file() or document_path.stat().st_size < 1_000:
            raise AssertionError(f"Missing tailored DOCX for {slug}.")
        if not role_report["docx"]["success"]:
            raise AssertionError(
                f"Evaluator structural checks failed for {document_path.name}."
            )

        reopened = Document(document_path)
        editable_text = "\n".join(
            paragraph.text
            for paragraph in reopened.paragraphs
            if paragraph.text
        )
        assert_required_text(editable_text, artifact=document_path)
        editable_details[slug] = {
            "editable_paragraphs": len(reopened.paragraphs),
            "editable_text_characters": len(editable_text),
        }
        (render_dir / f"{slug}.pdf").unlink(missing_ok=True)
        (preview_dir / f"{slug}-page-1.png").unlink(missing_ok=True)
        (summary_dir / f"{slug}.json").unlink(missing_ok=True)
        document_paths.append(document_path)

    # All ten files are converted in one office process. This keeps the CI
    # check representative while bounding startup cost and runtime.
    libreoffice = require_executable("libreoffice", "soffice")
    pdfinfo = require_executable("pdfinfo")
    pdftotext = require_executable("pdftotext")
    pdftoppm = require_executable("pdftoppm")
    with tempfile.TemporaryDirectory(prefix="resumeforge-lo-") as profile_dir:
        profile_uri = Path(profile_dir).resolve().as_uri()
        run(
            [
                libreoffice,
                "--headless",
                "--nologo",
                "--nodefault",
                "--nolockcheck",
                f"-env:UserInstallation={profile_uri}",
                "--convert-to",
                "pdf",
                "--outdir",
                str(render_dir),
                *[str(path) for path in document_paths],
            ]
        )

    summaries: list[dict] = []
    for role_report in role_reports:
        slug = role_report["slug"]
        document_path = document_dir / f"{slug}.docx"
        pdf_path = render_dir / f"{slug}.pdf"
        if not pdf_path.is_file() or pdf_path.stat().st_size < 1_000:
            raise AssertionError(
                f"LibreOffice did not create a usable PDF for {slug}."
            )

        info = run([pdfinfo, str(pdf_path)]).stdout
        pages = pdf_page_count(info, artifact=pdf_path)
        rendered_text = run([pdftotext, str(pdf_path), "-"]).stdout
        assert_required_text(rendered_text, artifact=pdf_path)

        preview_prefix = preview_dir / f"{slug}-page-1"
        run(
            [
                pdftoppm,
                "-png",
                "-f",
                "1",
                "-singlefile",
                "-r",
                "150",
                str(pdf_path),
                str(preview_prefix),
            ]
        )
        preview_path = preview_prefix.with_suffix(".png")
        if not preview_path.is_file() or preview_path.stat().st_size < 5_000:
            raise AssertionError(
                f"The first-page PNG for {slug} is missing or empty."
            )

        summary = {
            "slug": slug,
            "role": role_report["role"],
            "source_fixture": role_report["job_fixture"],
            "docx": relative_path(document_path, output_dir),
            "pdf": relative_path(pdf_path, output_dir),
            "preview": relative_path(preview_path, output_dir),
            "pages": pages,
            "docx_bytes": document_path.stat().st_size,
            "pdf_bytes": pdf_path.stat().st_size,
            "preview_bytes": preview_path.stat().st_size,
            "rendered_text_characters": len(rendered_text),
            "evaluator_structural_success": role_report["docx"][
                "success"
            ],
            **editable_details[slug],
        }
        (summary_dir / f"{slug}.json").write_text(
            json.dumps(summary, indent=2) + "\n",
            encoding="utf-8",
        )
        summaries.append(summary)

    (output_dir / "evaluation-report.json").write_text(
        json.dumps(evaluation_report, indent=2) + "\n",
        encoding="utf-8",
    )
    aggregate = {
        "fixture": relative_path(FIXTURE_PATH, PROJECT_ROOT),
        "source_docx": relative_path(source_path, output_dir),
        "role_count": len(summaries),
        "required_text": list(REQUIRED_TEXT),
        "page_range": {"minimum": 1, "maximum": 2},
        "roles": summaries,
    }
    (output_dir / "smoke-result.json").write_text(
        json.dumps(aggregate, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "role_count": len(summaries),
                "pages": {
                    summary["slug"]: summary["pages"]
                    for summary in summaries
                },
            }
        )
    )


if __name__ == "__main__":
    main()

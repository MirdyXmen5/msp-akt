from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from pathlib import Path

from openpyxl import load_workbook

from .excel_service import find_residual_price
from .schemas import ActForm


INPUT_DIR = Path(os.getenv("INPUT_DIR", Path(__file__).resolve().parents[2] / "входные данные"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", Path(__file__).resolve().parents[1] / "output"))
TEMPLATE_PATH = INPUT_DIR / "akt-template.xlsx"

CELL_MAP = {
    "name": "C26",
    "inventory_number": "U26",
    "unit": "AG26",
    "quantity": "AJ26",
    "residual_price": "AN26",
    "note": "E33",
    "sender_position": "D40",
    "sender_name": "U40",
    "receiver_position": "D43",
    "receiver_name": "U43",
}


def _apply_print_settings(sheet) -> None:
    sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
    sheet.page_margins.left = 0.25
    sheet.page_margins.right = 0.25
    sheet.page_margins.top = 0.25
    sheet.page_margins.bottom = 0.25


def _values_for_template(form: ActForm) -> dict[str, str]:
    values = form.model_dump()
    if not values.get("residual_price"):
        values["residual_price"] = find_residual_price(
            inventory_number=values.get("inventory_number", ""),
            name=values.get("name", ""),
        )
    return values


def _write_top_left_cells(workbook_path: Path, form: ActForm) -> None:
    workbook = load_workbook(workbook_path)
    sheet = workbook.active
    for worksheet in workbook.worksheets:
        _apply_print_settings(worksheet)
    values = _values_for_template(form)
    for field_name, cell in CELL_MAP.items():
        sheet[cell] = values.get(field_name, "")
    workbook.save(workbook_path)


def _convert_to_pdf(xlsx_path: Path, output_dir: Path) -> Path:
    libreoffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not libreoffice:
        raise RuntimeError("LibreOffice не найден. Он нужен для конвертации XLSX в PDF.")

    subprocess.run(
        [
            libreoffice,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(xlsx_path),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    pdf_path = output_dir / f"{xlsx_path.stem}.pdf"
    if not pdf_path.exists():
        raise RuntimeError("LibreOffice не создал PDF-файл.")
    return pdf_path


def generate_pdf(form: ActForm) -> Path:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Шаблон не найден: {TEMPLATE_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    document_id = uuid.uuid4().hex
    xlsx_path = OUTPUT_DIR / f"akt-{document_id}.xlsx"
    shutil.copy2(TEMPLATE_PATH, xlsx_path)
    _write_top_left_cells(xlsx_path, form)
    return _convert_to_pdf(xlsx_path, OUTPUT_DIR)

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook


WORKBOOK = Path("Book1.xlsx")
BACKUP = Path("Book1.backup.xlsx")


def normalize_name(value: object) -> str:
    if pd.isna(value):
        return ""

    name = str(value).strip()
    name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()
    name = re.sub(r"\s+", " ", name)
    return name.casefold()


def main() -> None:
    if not WORKBOOK.exists():
        raise FileNotFoundError(f"Excel file not found: {WORKBOOK}")

    if not BACKUP.exists():
        shutil.copy2(WORKBOOK, BACKUP)

    df = pd.read_excel(WORKBOOK, header=None, dtype=str)

    positions_by_name: dict[str, list[str]] = defaultdict(list)
    for position, employee_name in df.iloc[:, [6, 7]].itertuples(index=False):
        normalized_name = normalize_name(employee_name)
        if not normalized_name or normalized_name == "вакансия":
            continue
        if pd.isna(position):
            continue

        clean_position = re.sub(r"\s+", " ", str(position).strip())
        if clean_position and clean_position not in positions_by_name[normalized_name]:
            positions_by_name[normalized_name].append(clean_position)

    column_b_values: list[str | None] = []
    missing_names: set[str] = set()
    for employee_name in df.iloc[:, 0]:
        normalized_name = normalize_name(employee_name)
        positions = positions_by_name.get(normalized_name, [])
        column_b_values.append(" / ".join(positions) if positions else None)

        if normalized_name and not positions:
            missing_names.add(str(employee_name).strip())

    workbook = load_workbook(WORKBOOK)
    sheet = workbook.active
    for row_number, value in enumerate(column_b_values, start=1):
        sheet.cell(row=row_number, column=2).value = value
    workbook.save(WORKBOOK)

    filled_count = sum(value is not None for value in column_b_values)
    print(f"Filled column B for {filled_count} of {len(column_b_values)} rows.")
    print(f"Backup: {BACKUP}")

    if missing_names:
        print("Names from column A without a position in columns G/H:")
        for name in sorted(missing_names):
            print(f"- {name}")


if __name__ == "__main__":
    main()

from __future__ import annotations

import os
import re
import shutil
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import UploadFile


INPUT_DIR = Path(os.getenv("INPUT_DIR", Path(__file__).resolve().parents[2] / "входные данные"))
MOL_PATH = INPUT_DIR / "MOL.xlsx"

COLUMNS = {
    0: "employee_name",
    1: "inventory_number",
    2: "name",
    3: "quantity",
    4: "residual_price",
}

EMPLOYEE_COLUMNS = {
    0: "employee_name",
    1: "position",
}

SEARCH_ALIASES = {
    "моник": "монитор",
    "моники": "монитор",
    "монек": "монитор",
    "монитр": "монитор",
    "сисник": "системный блок",
    "системник": "системный блок",
    "комп": "компьютер",
    "компьют": "компьютер",
    "ноут": "ноутбук",
    "ноутбк": "ноутбук",
    "принт": "принтер",
    "ибп": "источник бесперебойного питания",
    "бесперебойник": "источник бесперебойного питания",
    "клава": "клавиатура",
    "мыш": "мышь",
}


def clean_text(value: object) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def normalize(value: object) -> str:
    return clean_text(value).casefold()


def normalize_for_search(value: object) -> str:
    text = normalize(value)
    for source, replacement in SEARCH_ALIASES.items():
        text = re.sub(rf"\b{re.escape(source)}\b", replacement, text)
    return text


def fuzzy_score(query: str, value: object) -> int:
    target = normalize_for_search(value)
    if not query or not target:
        return 0
    if query in target:
        return 100

    target_tokens = re.findall(r"\w+", target)
    query_tokens = re.findall(r"\w+", query)
    token_score = 0
    for query_token in query_tokens:
        best_token = max(
            (SequenceMatcher(None, query_token, target_token).ratio() for target_token in target_tokens),
            default=0,
        )
        token_score += best_token
    if query_tokens:
        token_score = token_score / len(query_tokens)

    full_score = SequenceMatcher(None, query, target).ratio()
    return round(max(token_score, full_score) * 100)


def apply_fuzzy_filter(
    df: pd.DataFrame,
    query: str,
    columns: list[str],
    threshold: int = 58,
) -> pd.DataFrame:
    q = normalize_for_search(query)
    if not q:
        return df.copy()

    scored = df.copy()
    score_columns = []
    for column in columns:
        score_column = f"_{column}_score"
        scored[score_column] = scored[column].map(lambda value: fuzzy_score(q, value))
        score_columns.append(score_column)

    scored["_search_score"] = scored[score_columns].max(axis=1)
    matched = scored[scored["_search_score"] >= threshold].copy()
    if matched.empty:
        return matched.drop(columns=score_columns + ["_search_score"], errors="ignore")

    matched = matched.sort_values("_search_score", ascending=False, kind="stable")
    return matched.drop(columns=score_columns + ["_search_score"], errors="ignore")


def _read_sheet(sheet_name: int) -> pd.DataFrame:
    try:
        return pd.read_excel(MOL_PATH, sheet_name=sheet_name, header=None, dtype=str)
    except ValueError as exc:
        raise ValueError("MOL.xlsx должен содержать два листа: оборудование и справочник сотрудников.") from exc


def _drop_header_row(df: pd.DataFrame) -> pd.DataFrame:
    if not df.empty and _looks_like_header(df.iloc[0]):
        return df.iloc[1:].copy()
    return df


def load_employee_directory() -> pd.DataFrame:
    if not MOL_PATH.exists():
        raise FileNotFoundError(f"Файл не найден: {MOL_PATH}")

    raw = _read_sheet(sheet_name=1)
    for column_index in EMPLOYEE_COLUMNS:
        if column_index not in raw.columns:
            raw[column_index] = ""

    df = raw[list(EMPLOYEE_COLUMNS)].rename(columns=EMPLOYEE_COLUMNS)
    for column in df.columns:
        df[column] = df[column].map(clean_text)

    df = _drop_header_row(df)
    df = df[df[["employee_name", "position"]].apply(lambda row: any(row), axis=1)].copy()
    df["_employee_key"] = df["employee_name"].map(normalize)
    df = df[df["_employee_key"].map(bool)]
    df = df.drop_duplicates(subset=["_employee_key"], keep="first")
    return df.drop(columns=["_employee_key"])


def load_mol() -> pd.DataFrame:
    if not MOL_PATH.exists():
        raise FileNotFoundError(f"Файл не найден: {MOL_PATH}")

    raw = _read_sheet(sheet_name=0)
    for column_index in COLUMNS:
        if column_index not in raw.columns:
            raw[column_index] = ""

    df = raw[list(COLUMNS)].rename(columns=COLUMNS)
    for column in df.columns:
        df[column] = df[column].map(clean_text)
    df["position"] = ""

    employee_directory = load_employee_directory()
    if not employee_directory.empty:
        positions_by_employee = dict(
            zip(
                employee_directory["employee_name"].map(normalize),
                employee_directory["position"],
            )
        )
        directory_positions = df["employee_name"].map(lambda value: positions_by_employee.get(normalize(value), ""))
        df["position"] = directory_positions.where(directory_positions.map(bool), df["position"])

    df = df[
        df[["employee_name", "position", "inventory_number", "name", "quantity", "residual_price"]]
        .apply(lambda row: any(row), axis=1)
    ].copy()
    return df


def find_residual_price(inventory_number: str = "", name: str = "") -> str:
    df = load_mol()
    df = _drop_header_row(df)

    normalized_inventory = normalize(inventory_number)
    if normalized_inventory:
        inventory_matches = df[df["inventory_number"].map(normalize) == normalized_inventory]
        if not inventory_matches.empty:
            return clean_text(inventory_matches.iloc[0].get("residual_price", ""))

    normalized_name = normalize(name)
    if normalized_name:
        name_matches = df[df["name"].map(normalize) == normalized_name]
        if len(name_matches) == 1:
            return clean_text(name_matches.iloc[0].get("residual_price", ""))

    return ""


def _looks_like_header(row: pd.Series) -> bool:
    joined = " ".join(normalize(value) for value in row)
    return any(marker in joined for marker in ("фио", "должность", "инвентар", "наименование"))


def records() -> list[dict[str, str]]:
    df = load_mol()
    df = _drop_header_row(df)
    return df.fillna("").to_dict(orient="records")


def suggestions(
    query: str = "",
    kind: Literal["all", "equipment", "employee"] = "all",
    limit: int = 40,
) -> list[dict[str, str]]:
    if kind == "equipment":
        df = pd.DataFrame(records())
        if df.empty:
            return []
        df = apply_fuzzy_filter(df, query, ["employee_name", "position", "inventory_number", "name"])
        df = df[df["name"].map(bool)]
        sort_columns = ["name", "inventory_number"]
        label_column = "name"
        deduplicate_by = ["name", "inventory_number"]
    elif kind == "employee":
        df = load_employee_directory()
        if df.empty:
            return []
        df = apply_fuzzy_filter(df, query, ["employee_name", "position"])
        df = df[df["employee_name"].map(bool)]
        sort_columns = ["employee_name", "position"]
        label_column = "employee_name"
        deduplicate_by = ["employee_name", "position"]
    else:
        df = pd.DataFrame(records())
        if df.empty:
            return []
        df = apply_fuzzy_filter(df, query, ["employee_name", "position", "inventory_number", "name"])
        df = df[df["name"].map(bool) | df["employee_name"].map(bool)]
        sort_columns = ["name", "employee_name"]
        label_column = "name"
        deduplicate_by = ["employee_name", "position", "inventory_number", "name"]

    df = df.drop_duplicates(subset=deduplicate_by).sort_values(sort_columns, key=lambda col: col.map(normalize))
    result = df.head(limit).fillna("").to_dict(orient="records")
    for item in result:
        item["id"] = "|".join(
            [
                item.get("employee_name", ""),
                item.get("position", ""),
                item.get("inventory_number", ""),
                item.get("name", ""),
            ]
        )
        if kind == "equipment" and item.get("inventory_number"):
            item["label"] = f"{item.get('name', '')} (Инв. №: {item.get('inventory_number', '')})"
        elif kind == "employee" and item.get("position"):
            item["label"] = f"{item.get('employee_name', '')} — {item.get('position', '')}"
        else:
            item["label"] = item.get(label_column) or item.get("employee_name") or item.get("name") or ""
    return result


async def replace_mol(upload: UploadFile) -> dict[str, str]:
    if not upload.filename or not upload.filename.lower().endswith(".xlsx"):
        raise ValueError("Загрузите файл .xlsx")

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    backup = MOL_PATH.with_suffix(".backup.xlsx")
    if MOL_PATH.exists():
        shutil.copy2(MOL_PATH, backup)

    try:
        with MOL_PATH.open("wb") as target:
            while chunk := await upload.read(1024 * 1024):
                target.write(chunk)

        # Validate the new file immediately so a bad upload fails loudly.
        load_mol()
    except Exception:
        if backup.exists():
            shutil.copy2(backup, MOL_PATH)
        raise
    return {"status": "ok", "filename": upload.filename}

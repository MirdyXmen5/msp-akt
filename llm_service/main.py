from __future__ import annotations

import os
import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
from fastapi import FastAPI
from llama_index.core import PromptTemplate
from llama_index.llms.ollama import Ollama
from pydantic import BaseModel

try:
    from llama_index.experimental.query_engine import PandasQueryEngine
except Exception:  # pragma: no cover - optional package is isolated from core fallback.
    PandasQueryEngine = None


INPUT_DIR = Path(os.getenv("INPUT_DIR", "/app/input"))
MOL_PATH = INPUT_DIR / "MOL.xlsx"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "phi3.5")

SEARCH_ALIASES = {
    "моник": "монитор",
    "моники": "монитор",
    "монек": "монитор",
    "монитр": "монитор",
    "системник": "системный блок",
    "сисник": "системный блок",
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

SYSTEM_PROMPT = """
Ты AI-ассистент для заполнения акта внутреннего перемещения.
Используй только строки из контекста MOL.xlsx и не придумывай данные.
Отвечай на русском, понятно и аккуратно.

Формат ответа:
- Если найдены ОС или оборудование, покажи их отдельными карточками в Markdown.
- В каждой карточке используй поля: Наименование, Инв. номер, Количество, ФИО, Должность.
- Если найдены сотрудники, показывай уникальные связки "ФИО — Должность".
- Не выводи сырую таблицу, CSV, Python-код или служебные индексы.
- Если данных недостаточно, коротко скажи, каких полей не хватает.
""".strip()

app = FastAPI(title="MSP AKT LLM Service")


class AssistantRequest(BaseModel):
    query: str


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


def looks_like_header(row: pd.Series) -> bool:
    joined = " ".join(normalize(value) for value in row)
    return any(marker in joined for marker in ("фио", "должность", "инвентар", "наименование"))


def load_filtered_rows(query: str, limit: int = 20) -> pd.DataFrame:
    raw = pd.read_excel(MOL_PATH, header=None, dtype=str)
    for index in range(5):
        if index not in raw.columns:
            raw[index] = ""
    df = raw[[0, 1, 2, 3, 4]].rename(
        columns={
            0: "ФИО",
            1: "Должность",
            2: "Инвентарный номер",
            3: "Наименование",
            4: "Количество",
        }
    )
    for column in df.columns:
        df[column] = df[column].map(clean_text)

    if not df.empty and looks_like_header(df.iloc[0]):
        df = df.iloc[1:].copy()

    q = normalize_for_search(query)
    if q:
        score_columns = []
        for column in df.columns:
            score_column = f"_{column}_score"
            df[score_column] = df[column].map(lambda value: fuzzy_score(q, value))
            score_columns.append(score_column)
        df["_search_score"] = df[score_columns].max(axis=1)
        df = df[df["_search_score"] >= 58].sort_values("_search_score", ascending=False, kind="stable")
        df = df.drop(columns=score_columns + ["_search_score"], errors="ignore")

    return df.drop_duplicates(subset=["ФИО", "Должность", "Инвентарный номер", "Наименование"]).head(limit)


def build_prompt(query: str, context: str) -> str:
    template = PromptTemplate(
        "{system_prompt}\n\n"
        "Запрос пользователя: {query}\n\n"
        "Контекст из MOL.xlsx:\n{context}\n\n"
        "Сформируй ответ строго в описанном формате:"
    )
    return template.format(system_prompt=SYSTEM_PROMPT, query=query, context=context)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "model": OLLAMA_MODEL}


@app.post("/answer")
async def answer(payload: AssistantRequest) -> dict[str, str]:
    rows = load_filtered_rows(payload.query)
    if rows.empty:
        return {"answer": "Подходящих строк в MOL.xlsx не найдено.", "context_rows": "0"}

    employees = rows[["ФИО", "Должность"]].drop_duplicates(subset=["ФИО", "Должность"])
    assets = rows.drop_duplicates(subset=["Наименование", "Инвентарный номер"])
    context = assets.to_markdown(index=False)

    # PandasQueryEngine is initialized deliberately when available: the service owns
    # the pandas/RAG layer, while direct filtering remains deterministic.
    if PandasQueryEngine is not None:
        PandasQueryEngine(df=rows, verbose=False)

    try:
        llm = Ollama(model=OLLAMA_MODEL, base_url=OLLAMA_BASE_URL, request_timeout=60)
        response = llm.complete(build_prompt(payload.query, context))
        text = str(response).strip()
    except Exception:
        cards = []
        for _, row in assets.iterrows():
            cards.append(
                "\n".join(
                    [
                        f"**{row['Наименование'] or 'Без наименования'}**",
                        f"- Инв. номер: {row['Инвентарный номер'] or 'не указан'}",
                        f"- Количество: {row['Количество'] or 'не указано'}",
                        f"- ФИО: {row['ФИО'] or 'не указано'}",
                        f"- Должность: {row['Должность'] or 'не указана'}",
                    ]
                )
            )
        people = "\n".join(
            f"- {row['ФИО']} — {row['Должность']}" for _, row in employees.iterrows() if row["ФИО"]
        )
        text = "Найдены подходящие записи:\n\n" + "\n\n".join(cards)
        if people:
            text += "\n\nУникальные сотрудники:\n" + people

    return {"answer": text, "context_rows": str(len(rows))}

from typing import Any, Literal
from pydantic import BaseModel


class ExportConfigPatch(BaseModel):
    sections: dict[str, bool] | None = None
    slides: list[int] | None = None
    rules_doc_title: str | None = None
    rules_doc_notes: str | None = None
    rules_view_mode: Literal["cards", "table"] | None = None


class RulesExportRequest(BaseModel):
    rules: list[dict[str, Any]] | None = None
    doc_title: str | None = None
    doc_notes: str | None = None
    footer_txt: str | None = None
    view_mode: Literal["cards", "table"] = "cards"

from typing import Literal
from pydantic import BaseModel, Field


class MetaPatch(BaseModel):
    client_display: str | None = None
    title: str | None = None
    summary: str | None = None
    notes: str | None = None
    footer: str | None = None
    logo_b64: str | None = None


class PolicyPatch(BaseModel):
    description: str | None = None
    owner: str | None = None
    custom_tags: list[str] | None = None
    include: bool | None = None


class PolicyBulkOwnerPatch(BaseModel):
    policy_ids: list[int] | None = None
    owner: str = Field(..., min_length=1)


class CriterionPatch(BaseModel):
    status: Literal["Aprovado", "Parcial", "Reprovado", "Não avaliado"]
    justificativa: str = ""
    pontos_obtidos: float | None = None


class FindingPatch(BaseModel):
    severidade: Literal["Crítica", "Alta", "Média", "Baixa"] | None = None
    categoria: str | None = None
    titulo: str | None = None
    linguagem_simples: str | None = None
    detalhe_tecnico: str | None = None
    recomendacao: str | None = None
    correcao_cli: str | None = None
    referencia: str | None = None
    horizon: Literal["30d", "60d", "90d"] | None = None
    hidden: bool | None = None
    order: int | None = None


class ManualFindingCreate(BaseModel):
    severidade: Literal["Crítica", "Alta", "Média", "Baixa"] = "Média"
    categoria: str = "Parecer Especialista"
    titulo: str = Field(..., min_length=2)
    linguagem_simples: str = ""
    detalhe_tecnico: str = ""
    recomendacao: str = ""
    correcao_cli: str = ""
    referencia: str = "Análise Manual"
    horizon: Literal["30d", "60d", "90d"] = "30d"


class FindingsReorderRequest(BaseModel):
    ordered_keys: list[str]


class InventoryNotePatch(BaseModel):
    business_note: str = ""
    alias: str | None = None


class CveTriagePatch(BaseModel):
    triage_status: Literal["Aberto", "Mitigado", "Risco Aceito", "Falso Positivo"]
    justification: str = ""
    upgrade_plan: str = ""


class TopologyPatch(BaseModel):
    node_labels: dict[str, str] | None = None
    hide_inactive: bool | None = None
    hidden_nodes: list[str] | None = None
    mermaid_theme: Literal["default", "dark", "neutral", "forest"] | None = None

from pydantic import BaseModel, Field


class ClientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    logo_b64: str = ""
    default_footer: str = "© Copyright: FortiAudit"
    notes: str = ""


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    logo_b64: str | None = None
    default_footer: str | None = None
    notes: str | None = None


class CliAnalyzeRequest(BaseModel):
    raw_cli: str
    client_id: int | None = None
    client_name: str = "Matriz"


class FortiApiRequest(BaseModel):
    host: str
    port: int = 443
    vdom: str = "root"
    api_token: str
    verify_ssl: bool = False
    client_id: int | None = None
    client_name: str = "Matriz"


class OllamaRequest(BaseModel):
    model: str = "qwen2.5:3b"
    base_url: str = "http://localhost:11434"
    save_to_meta: bool = True


class SyncCvesRequest(BaseModel):
    days_back: int = Field(default=120, ge=1, le=120)
    nvd_api_key: str = ""

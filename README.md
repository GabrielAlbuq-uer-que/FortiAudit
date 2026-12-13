# 🛡️ FortiAudit v3 — Plataforma Modular de Documentação, Topologia & Auditoria FortiGate

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Modular-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Local_DB-003B57?logo=sqlite&logoColor=white)
![Frontend](https://img.shields.io/badge/HTML5_%2B_Vanilla_JS-ES_Modules-F7DF1E?logo=javascript&logoColor=black)
![FortiOS](https://img.shields.io/badge/FortiGate-FortiOS-EE3124)
![Privacy](https://img.shields.io/badge/100%25_Local-Zero_Cloud-16A34A)

O **FortiAudit v3** é uma aplicação web local de arquitetura **SaaS modular** construída para automatizar a documentação técnica, o mapeamento de topologia e a auditoria de postura de segurança de firewalls **Fortinet FortiGate**.

Sem Node.js, sem bundlers e sem envio de dados para nuvem, a aplicação persiste snapshots brutos imutáveis em **SQLite** (`data/fortiaudit.db`), permite **edições pontuais em cada módulo** com recálculo ao vivo do **Score CIS** e propaga imediatamente todos os ajustes para os entregáveis (**PDF, Word `.docx`, Excel `.xlsx`, PowerPoint `.pptx`, Panorama HTML/PDF e Relação de Regras**).

---

## 📸 Preview da Aplicação

### Clientes & Histórico de Auditorias
![Clientes e Histórico de Auditorias](docs/screenshots/clientes-historico.png)

### Panorama Executivo
![Panorama Executivo](docs/screenshots/panorama-executivo.jpg)

### Relação de Regras de Firewall (Top-Down)
![Relação de Regras Top-Down](docs/screenshots/regras-top-down.jpg)

---

## ✨ Principais Recursos (v3)

* **3 Modos de Coleta FortiGate:**
  * **📁 Upload `.conf` / `.txt` / `.log`** (drag-and-drop) com sanitização automática em memória de senhas, `psksecret` e hashes `ENC`.
  * **💻 Saída CLI colada** (dumps parciais ou `show full-configuration`).
  * **🔌 REST API FortiOS (Somente Leitura):** coleta backup completo (escopo `global` com fallback `vdom`) + telemetria de `hit_count` das políticas para detectar regras sem uso (`0 Hits`).
* **Persistência "Raw Imutável + Overrides Pontuais" (SQLite):**
  * Gestão multi-cliente com logo padrão, rodapé e histórico completo de snapshots.
  * **Comparativo Histórico (Diff):** compara quaisquer dois snapshots do mesmo cliente exibindo variação de Score CIS, critérios alterados, regras adicionadas/removidas/modificadas e achados resolvidos vs. novos.
  * **Restauração em 1 Clique:** qualquer edição pontual pode ser revertida instantaneamente ao valor original extraído do firewall.
* **Score CIS FortiGate (13 Critérios Ponderados) com Recálculo ao Vivo:**
  * Gráficos interativos (**Chart.js** — Donut do Score + Barras por Pilar) e override pontual por critério mediante justificativa técnica, recalculando `pontos_obtidos`, `peso_aplicavel`, `cobertura_pct`, `score` e `grade` na hora.
* **Regras Top-Down Editáveis:**
  * Alternância **Cards / Tabela**, filtros instantâneos (busca, par de interfaces, status, Alertas, Permissivas, WAN sem UTM/SSL, Sem Log, Shadow Rules e 0 Hits), edição inline de descrição, responsável, tags customizadas e ações em lote.
* **Melhorias & Plano de Ação (30/60/90 dias):**
  * Edição pontual de severidade, impacto, evidência, recomendação e CLI, definição de prazo (`30d / 60d / 90d`), ocultação/reativação de falsos positivos, reordenação, criação de **achados manuais** e cópia de comandos CLI em 1 clique.
* **Topologia Interativa (Mermaid v11 Nativo) & Matriz Inter-VLAN:**
  * Renderização direta no DOM com zoom (`+` / `-` / `100%`), troca de tema, download **SVG/PNG**, renomeação de rótulos de nós (ex.: `wan1` → `Link Dedicado Claro`) e ocultação de interfaces `down`.
* **Firmware (EoS) & Triagem de CVEs PSIRT:**
  * Cruzamento contextual com a base local **NVD API 2.0 + CISA KEV** (sincronizável mesmo sem configuração carregada) e triagem por CVE (*Aberto*, *Mitigado*, *Risco Aceito*, *Falso Positivo*) com justificativa e plano de upgrade.
* **Inventário Técnico Anotável:**
  * Sub-abas para **Interfaces & VLANs**, **Shadow Rules**, **VIPs & Órfãos** e **VPNs IPsec** com descrições de negócio persistidas e exportadas no Excel.
* **Estúdio de Relatórios & Slides:**
  * Controle granular para ligar/desligar seções dos relatórios (**PDF / DOCX / XLSX**) e escolher exatamente quais slides (1 a 8) compõem a apresentação executiva **PowerPoint (`.pptx`)**.
* **IA Local Opcional (Ollama):**
  * Geração de parecer executivo restrita exclusivamente a `localhost` / `127.0.0.1`.
* **Design System Dual-Theme:**
  * Alternância instantânea entre **SOC Dark Mode** (padrão) e **Enterprise Clean Light Mode**, salva em `localStorage`.

---

## 🗂️ Arquitetura de Diretórios

```text
FortiAudit/
├── run.py                          # Entrypoint único (uvicorn em 127.0.0.1:8000)
├── requirements.txt                # Dependências Python da aplicação
├── data/
│   ├── fortiaudit.db               # SQLite criado automaticamente na inicialização (ignorado no git)
│   └── fortios_advisories.json     # Base local de EoS e CVEs Fortinet PSIRT
│
├── engine/                         # Módulos puros de negócio
│   ├── __init__.py
│   ├── fortigate_engine.py         # Parser stack-based, Shadow Rules, VIPs órfãos e Score CIS
│   ├── topology_builder.py         # Diagrama Mermaid v11, PNG e Matriz Inter-VLAN
│   ├── panorama_view.py            # Painel executivo HTML/CSS/SVG
│   ├── report_builder.py           # Geradores PDF (ReportLab), DOCX, Excel e cliente Ollama local
│   ├── slides_builder.py           # Gerador de apresentação executiva PowerPoint (.pptx)
│   └── sync_cves.py                # Sincronização somente-leitura NVD API 2.0 + CISA KEV
│
├── backend/                        # API FastAPI modular + SQLite
│   ├── main.py                     # App FastAPI, MIME types, anti-cache, StaticFiles e /api/health
│   ├── db.py                       # Conexão sqlite3 nativo, schema e CRUD base
│   ├── resolver.py                 # Mescla snapshot bruto + overrides e recalcula Score CIS
│   ├── schemas/                    # Modelos Pydantic (workspace, overrides, exports)
│   ├── services/                   # fortios_api, audit_service (ingestão + Diff), export_service
│   └── routers/                    # 11 routers: clients, audits, policies, criteria, findings,
│                                   # inventory, firmware, topology, exports, cves, ai
│
└── frontend/                       # SPA Vanilla HTML5 + CSS3 + ES Modules nativos
    ├── index.html
    ├── css/                        # tokens.css, layout.css, components.css, main.css, views/
    └── js/
        ├── main.js                 # Bootstrap e controle global
        ├── core/                   # api.js, store.js, router.js, dom.js
        ├── components/             # kpi-bar.js, modal.js, drawer.js, toast.js
        └── views/                  # clients, panorama, rules, criteria, findings,
                                    # topology, firmware, inventory, report_studio, cve_sync
```

---

## 🚀 Instalação e Execução Local

### 1. Pré-requisitos
- **Python 3.12+**
- *(Opcional)* **WeasyPrint** (para PDF do Panorama e Relação de Regras) e **Ollama** rodando em `http://localhost:11434` para resumos executivos com IA local.

### 2. Instalar dependências
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Iniciar a aplicação
```bash
python run.py
```

Acesse no navegador:
- **Interface Web:** `http://127.0.0.1:8000`
- **Diagnóstico / Health Check:** `http://127.0.0.1:8000/api/health`
- **Documentação OpenAPI (Swagger):** `http://127.0.0.1:8000/docs`

---

## 🔌 Principais Endpoints da API

| Domínio | Endpoints |
| :--- | :--- |
| **Saúde** | `GET /api/health` |
| **Clientes** | `GET/POST /api/clients`, `GET/PATCH/DELETE /api/clients/{id}`, `GET /api/clients/{id}/audits` |
| **Auditorias & Diff** | `POST /api/audits/upload`, `POST /api/audits/cli`, `POST /api/audits/api`, `GET/DELETE /api/audits/{id}`, `PATCH /api/audits/{id}/meta`, `GET /api/audits/diff?base_id=X&target_id=Y` |
| **Overrides Pontuais** | `PATCH /api/audits/{id}/policies/{pid}`, `PATCH /api/audits/{id}/policies/bulk`, `PATCH /api/audits/{id}/criteria/{cid}`, `PATCH /api/audits/{id}/findings/{key}`, `POST /api/audits/{id}/findings/manual`, `PATCH /api/audits/{id}/inventory/{kind}/{key}`, `PATCH /api/audits/{id}/firmware/cves/{cve}`, `PATCH /api/audits/{id}/topology` |
| **Restaurar Original** | `DELETE /api/audits/{id}/overrides/{scope}/{item_key}` |
| **Entregáveis** | `PATCH /api/audits/{id}/export-config`, `GET /api/audits/{id}/export/{pdf\|docx\|xlsx\|pptx\|panorama_html\|panorama_pdf\|topology_png}`, `POST /api/audits/{id}/export/rules/{pdf\|html\|xlsx\|csv}` |
| **CVEs & IA Local** | `GET /api/cves`, `POST /api/cves/sync`, `POST /api/audits/{id}/ai/summary` |

---

## 🔒 Privacidade e Segurança

* **Processamento 100% Local:** configurações de firewall nunca deixam a máquina local.
* **Sanitização Automática:** segredos (`password`, `psksecret`, `community`, `private-key`, `ENC ...`) são mascarados no parser antes de qualquer exibição ou persistência.
* **Tráfego Externo Estritamente Controlado:** apenas consultas públicas somente-leitura à **NVD API 2.0 / CISA KEV** (no módulo de sincronização de CVEs) e **Ollama restrito a `localhost`**.
* **Proteção XSS no Front-end:** toda saída dinâmica no DOM passa por sanitização (`esc()`).

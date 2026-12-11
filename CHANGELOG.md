# Changelog — FortiAudit

Todas as mudanças notáveis deste projeto são documentadas neste arquivo.

## [v3.0.0] — FortiAudit SaaS Modular (2026-12-11)

### Novidades
- **Nova Arquitetura SaaS Modular 100% Local:** migração para back-end **FastAPI modular** (`FortiAudit/backend/`) com persistência nativa em **SQLite** (`data/fortiaudit.db`) e front-end SPA em **HTML5 + CSS3 + Vanilla JS (ES Modules nativos)** sem Node.js ou bundlers.
- **Padrão "Raw Imutável + Overrides Pontuais":** tabelas `clients`, `audits` e `audit_overrides` permitindo edições pontuais em todos os módulos sem sobrescrever o dump original, com restauração em 1 clique (`DELETE /api/audits/{id}/overrides/{scope}/{item_key}`).
- **Multi-Cliente & Comparativo Histórico (Diff):** CRUD completo de clientes com logo padrão, histórico de snapshots e comparativo Diff entre auditorias (variação do Score CIS, critérios alterados, regras adicionadas/removidas/modificadas e achados resolvidos vs. novos).
- **Recálculo CIS ao Vivo:** gráficos **Chart.js** (Donut + Barras por Pilar) e override pontual de critérios CIS com justificativa técnica recalculando Score, Nota e cobertura imediatamente.
- **10 Telas Interativas:** Clientes & Histórico, Panorama Executivo (com edição direta e Ollama local), Regras Top-Down (Cards/Tabela, filtros, tags, edição inline e ações em lote), Critérios CIS, Melhorias/Findings (edição, achados manuais, horizonte `30d/60d/90d`, ocultar falsos positivos e reordenação), Topologia & VLANs (Mermaid v11 nativo no DOM, zoom, SVG/PNG, rótulos customizados e Matriz Inter-VLAN), Firmware & Triagem de CVEs, Inventário anotável, **Estúdio de Relatórios & Slides** e **Base Local de CVEs** (NVD API 2.0 + CISA KEV).
- **Estúdio de Relatórios & Slides:** seleção granular de seções nos relatórios (**PDF, DOCX, XLSX**) e seleção de slides (1–8) na apresentação executiva **PowerPoint (`.pptx`)**, com propagação imediata de todas as edições.
- **3 Modos de Coleta:** Upload `.conf/.txt/.log` (drag-and-drop), saída CLI colada e **REST API FortiOS (Somente Leitura)** com coleta de `hit_count` das políticas.
- **Design System Dual-Theme:** alternância instantânea entre **SOC Dark Mode** e **Enterprise Clean Light Mode** persistida em `localStorage`.
- **Diagnóstico & Estáticos:** `GET /api/health`, MIME types explícitos (`.js`, `.mjs`, `.css`, `.svg`) e `Cache-Control: no-store`.

---

## [v1.0.0] — Versão Inicial (2026-12-07)
- Parser FortiOS, Score CIS ponderado (13 critérios), Shadow Rules, VIPs órfãos, Topologia Mermaid/PNG, Panorama Executivo, exportação PDF/DOCX/XLSX e sincronização local de CVEs (interface inicial em Streamlit).

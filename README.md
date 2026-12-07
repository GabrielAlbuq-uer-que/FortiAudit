# 🛡️ FortiAudit — Automação de Documentação & Auditoria FortiGate

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![FortiOS](https://img.shields.io/badge/FortiGate-FortiOS-EE3124)
![Privacy](https://img.shields.io/badge/100%25_Local-Zero_Cloud-16A34A)

O **FortiAudit** é uma aplicação web local desenvolvida em Python para automatizar a documentação técnica, o mapeamento de topologia e a auditoria de postura de segurança de firewalls **Fortinet FortiGate** a partir da saída da CLI ou do backup `.conf`.

Construído para eliminar o trabalho manual em entregas de infraestrutura e SOC, o projeto traduz configurações brutas em um **Score CIS auditável**, **Panorama Executivo**, relação documental de regras **Top-Down** e relatórios em **PDF, Word (`.docx`) e Excel (`.xlsx`)** — processando os dados do firewall 100% offline.

---

## ✨ Principais Funcionalidades

* **Parser Nativo FortiOS (Stack-Based):** Lê blocos aninhados (`config / edit / next / end`), VDOMs, backups `.conf` da GUI e dumps SSH, mascarando automaticamente senhas, `psksecret` e hashes `ENC` em memória.
* **Score de Segurança CIS FortiGate (13 Critérios Ponderados):** Calcula uma nota de 0 a 100 com memória de cálculo transparente e normalização automática para dumps parciais (gestão WAN, TrustedHosts/MFA, Local-in Policies, SD-WAN, UTM, SSL Inspection, VIPs, IPsec, SSL-VPN, SIEM/Syslog e SNMPv3).
* **Auditoria Profunda de Políticas:** Detecta *Shadow Rules* (regras inalcançáveis no fluxo Top-Down), VIPs órfãos e políticas de saída WAN sem inspeção SSL.
* **Ciclo de Vida de Firmware (EoS) & Base de CVEs Sincronizável:** Cruza a versão SemVer do FortiOS contra advisories locais com priorização contextual (CVEs críticos só elevam a severidade se o módulo afetado estiver ativo) e conta com **atualização em 1 clique via NVD API 2.0 + CISA KEV**.
* **Relação de Regras por Interface (Top-Down):** Organiza as políticas por par de interfaces (`Origem → Destino`) na ordem exata de avaliação (*First-Match*), com descrições objetivas editáveis, indicação de *Implicit Deny (ID #0)* e exportação em **HTML** e **CSV**.
* **Topologia Automática & Matriz Inter-VLAN:** Gera diagramas em **Mermaid** e **PNG** (embutidos no PDF/DOCX) conectando links WAN/SD-WAN, FortiGate, VLANs e VIPs.
* **Panorama Executivo & Exportação Multi-Formato:** Painel visual sem jargão técnico pronto para diretoria (exportável em **PDF** e **HTML**), além de relatórios completos em **DOCX**, **PDF** e **Excel**.
* **IA Local Opcional (Ollama):** Integração via streaming com modelos leves locais (ex.: `qwen2.5:3b`) para redigir pareceres executivos e roadmaps 30/60/90 dias sem enviar dados sensíveis para a nuvem.

---

## 📸 Capturas de Tela

### Visualização das Regras
![Visualização das Regras](docs/screenshots/Preview1-2.png)

### Critérios do Score CIS
![Critérios do Score CIS](docs/screenshots/Preview%201.png)

---

## 🗂️ Arquitetura do Projeto

```text
FortiAudit/
├── app.py                   # Interface web principal (Streamlit)
├── fortigate_engine.py      # Sanitização, parser FortiOS, auditoria profunda e Score CIS
├── panorama_view.py         # Painel executivo visual (HTML/CSS/SVG + exportação PDF)
├── policies_dashboard.py    # Relação documental de regras por interface (Top-Down)
├── topology_builder.py      # Gerador de topologia (Mermaid + PNG) e matriz inter-VLAN
├── report_builder.py        # Exportação nativa em PDF (ReportLab), DOCX e Excel
├── sync_cves.py             # Sincronizador da base local de CVEs (NVD API 2.0 + CISA KEV)
├── fortios_advisories.json  # Base local de EoS e CVEs Fortinet PSIRT
└── requirements.txt         # Dependências Python

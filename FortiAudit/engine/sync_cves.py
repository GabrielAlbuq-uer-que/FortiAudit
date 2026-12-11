import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import requests

ADVISORIES_PATH = Path(__file__).resolve().parent.parent / "data" / "fortios_advisories.json"
NVD_API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CISA_KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def _clean_semver(ver: str | None) -> str | None:
    if not ver:
        return None
    m = re.search(r"(\d+\.\d+\.\d+)", str(ver))
    return m.group(1) if m else None


def _decrement_patch(ver: str) -> str:
    """Converte versionEndExcluding (ex.: 7.4.3) para max inclusivo (7.4.2)."""
    parts = [int(x) for x in ver.split(".")]
    if parts[2] > 0:
        parts[2] -= 1
    return f"{parts[0]}.{parts[1]}.{parts[2]}"


def _infer_module(description: str) -> str:
    d = description.lower()
    if "ssl-vpn" in d or "ssl vpn" in d or "sslvpn" in d:
        return "ssl_vpn"
    if "fgfm" in d or "fgfmd" in d or "fortimanager" in d:
        return "fgfm"
    if any(k in d for k in ("administrative interface", "gui", "web interface", "node.js", "websocket", "https")):
        return "wan_mgmt"
    return "any"


def _fetch_cisa_kev_fortinet() -> set[str]:
    """Retorna o conjunto de CVEs da Fortinet listados no catálogo CISA KEV."""
    try:
        resp = requests.get(CISA_KEV_URL, timeout=20)
        resp.raise_for_status()
        vulns = resp.json().get("vulnerabilities", [])
        return {
            v["cveID"]
            for v in vulns
            if "fortinet" in v.get("vendorProject", "").lower()
            or "fortios" in v.get("product", "").lower()
        }
    except Exception:
        return set()


def _extract_fortios_ranges(cve_item: dict) -> list[dict]:
    """Extrai faixas de versão afetadas de FortiOS do bloco configurations do NVD."""
    ranges = []
    seen = set()
    for cfg in cve_item.get("configurations", []):
        for node in cfg.get("nodes", []):
            for match in node.get("cpeMatch", []):
                criteria = match.get("criteria", "").lower()
                if not match.get("vulnerable") or "fortinet:fortios" not in criteria:
                    continue

                v_min = _clean_semver(match.get("versionStartIncluding"))
                v_max_inc = _clean_semver(match.get("versionEndIncluding"))
                v_end_exc = _clean_semver(match.get("versionEndExcluding"))

                # Caso o CPE aponte para uma versão específica sem range
                if not v_min and not v_max_inc and not v_end_exc:
                    cpe_parts = criteria.split(":")
                    exact = _clean_semver(cpe_parts[5]) if len(cpe_parts) > 5 else None
                    if exact:
                        v_min = v_max_inc = exact

                if v_min and (v_max_inc or v_end_exc):
                    v_max = v_max_inc or _decrement_patch(v_end_exc)
                    fixed = v_end_exc or f"> {v_max}"
                    key = (v_min, v_max)
                    if key not in seen:
                        seen.add(key)
                        ranges.append({"min": v_min, "max": v_max, "fixed": fixed})
    return ranges


def sync_advisories(
    advisories_path: Path = ADVISORIES_PATH,
    days_back: int = 120,
    nvd_api_key: str | None = None,
) -> dict:
    """
    Sincroniza fortios_advisories.json com NVD API 2.0 + CISA KEV,
    preservando a tabela de branches EoS e CVEs já cadastrados.
    """
    if advisories_path.exists():
        base = json.loads(advisories_path.read_text(encoding="utf-8"))
    else:
        base = {"updated_at": "", "source": "NVD API 2.0 + CISA KEV", "branches": {}, "cves": []}

    kev_set = _fetch_cisa_kev_fortinet()

    end_dt = datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(days=min(days_back, 120))  # Limite da API NVD: 120 dias por janela
    params = {
        "virtualMatchString": "cpe:2.3:o:fortinet:fortios",
        "pubStartDate": start_dt.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "pubEndDate": end_dt.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "resultsPerPage": 100,
    }
    headers = {"apiKey": nvd_api_key.strip()} if nvd_api_key and nvd_api_key.strip() else {}

    resp = requests.get(NVD_API_URL, params=params, headers=headers, timeout=35)
    resp.raise_for_status()
    vulns = resp.json().get("vulnerabilities", [])

    existing_by_id = {c["cve"]: c for c in base.get("cves", [])}
    added, updated = 0, 0

    for item in vulns:
        cve = item.get("cve", {})
        cve_id = cve.get("id")
        if not cve_id:
            continue

        # Extrair CVSS v3.1 / v3.0
        metrics = cve.get("metrics", {})
        cvss_score = 0.0
        for key in ("cvssMetricV31", "cvssMetricV30"):
            if metrics.get(key):
                cvss_score = float(metrics[key][0]["cvssData"].get("baseScore", 0.0))
                break

        # Filtra apenas Alta (>= 7.0) ou listada no CISA KEV
        is_kev = cve_id in kev_set
        if cvss_score < 7.0 and not is_kev:
            continue

        ranges = _extract_fortios_ranges(cve)
        if not ranges:
            continue

        descs = cve.get("descriptions", [])
        desc_en = next((d["value"] for d in descs if d.get("lang") == "en"), "")
        short_title = (desc_en[:140].rstrip() + "...") if len(desc_en) > 140 else desc_en
        if is_kev and "[CISA KEV]" not in short_title:
            short_title = f"[CISA KEV] {short_title}"

        severity = "Crítica" if (cvss_score >= 9.0 or is_kev) else "Alta"
        entry = {
            "cve": cve_id,
            "cvss": cvss_score,
            "severity": severity,
            "title": short_title or f"Vulnerabilidade FortiOS {cve_id}",
            "module": _infer_module(desc_en),
            "known_exploited": is_kev,
            "affected_ranges": ranges,
            "recommendation": f"Atualizar FortiOS para a versão corrigida indicada no boletim FortiGuard ({cve_id}).",
        }

        if cve_id in existing_by_id:
            existing_by_id[cve_id].update(entry)
            updated += 1
        else:
            existing_by_id[cve_id] = entry
            added += 1

    # Ordena CVEs mais recentes e críticos primeiro
    merged_cves = sorted(
        existing_by_id.values(),
        key=lambda x: (x.get("known_exploited", False), x.get("cvss", 0), x.get("cve", "")),
        reverse=True,
    )

    base["updated_at"] = date.today().isoformat()
    base["source"] = "NVD API 2.0 + CISA KEV (sincronização local)"
    base["cves"] = merged_cves
    advisories_path.write_text(json.dumps(base, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "added": added,
        "updated": updated,
        "total": len(merged_cves),
        "kev_fortinet_total": len(kev_set),
        "updated_at": base["updated_at"],
    }


if __name__ == "__main__":
    summary = sync_advisories()
    print(f"Base atualizada em {summary['updated_at']}: +{summary['added']} novos, {summary['updated']} atualizados (Total: {summary['total']} CVEs).")
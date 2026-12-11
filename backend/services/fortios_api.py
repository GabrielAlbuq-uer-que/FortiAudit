import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def fetch_fortigate_via_api(
    host: str,
    api_token: str,
    port: int = 443,
    vdom: str = "root",
    verify_ssl: bool = False,
    timeout: int = 25,
) -> tuple[str, dict]:
    """
    Cliente REST API FortiOS (Somente Leitura).
    Retorna (raw_conf_text, runtime_metadata com policy_hits).
    """
    base_url = f"https://{host.strip()}:{int(port)}"
    headers = {
        "Authorization": f"Bearer {api_token.strip()}",
        "Accept": "application/json",
    }

    # 1. Valida conectividade e metadados do sistema
    status_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/status",
        headers=headers,
        params={"vdom": vdom},
        verify=verify_ssl,
        timeout=timeout,
    )
    status_resp.raise_for_status()
    status_json = status_resp.json()

    # 2. Baixa backup completo (global, com fallback para escopo vdom em caso de 403)
    backup_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/config/backup",
        headers=headers,
        params={"scope": "global"},
        verify=verify_ssl,
        timeout=timeout,
    )
    if backup_resp.status_code == 403:
        backup_resp = requests.get(
            f"{base_url}/api/v2/monitor/system/config/backup",
            headers=headers,
            params={"scope": "vdom", "vdom": vdom},
            verify=verify_ssl,
            timeout=timeout,
        )
    backup_resp.raise_for_status()

    # 3. Coleta hit_count das políticas de firewall (opcional)
    policy_hits: dict[str, int] = {}
    try:
        pol_resp = requests.get(
            f"{base_url}/api/v2/monitor/firewall/policy",
            headers=headers,
            params={"vdom": vdom},
            verify=verify_ssl,
            timeout=timeout,
        )
        if pol_resp.ok:
            for item in pol_resp.json().get("results", []):
                pid = str(item.get("policyid", ""))
                if pid:
                    policy_hits[pid] = int(item.get("hit_count", 0))
    except Exception:
        pass

    meta = {
        "serial": status_json.get("serial", ""),
        "version": status_json.get("version", ""),
        "build": status_json.get("build", ""),
        "vdom": vdom,
        "policy_hits": policy_hits,
    }
    return backup_resp.text, meta

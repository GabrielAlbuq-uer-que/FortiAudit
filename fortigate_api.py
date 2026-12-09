import urllib3
import requests

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def fetch_fortigate_config_via_api(
    host: str,
    api_token: str,
    port: int = 443,
    vdom: str = "root",
    verify_ssl: bool = False,
    timeout: int = 20,
) -> tuple[str, dict]:
    """
    Conecta na REST API do FortiOS (Read-Only) e retorna:
    (raw_conf_text, runtime_metadata)
    """
    base_url = f"https://{host.strip()}:{int(port)}"
    headers = {
        "Authorization": f"Bearer {api_token.strip()}",
        "Accept": "application/json",
    }

    # 1. Valida conectividade e coleta metadados do sistema
    status_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/status",
        headers=headers,
        params={"vdom": vdom},
        verify=verify_ssl,
        timeout=timeout,
    )
    status_resp.raise_for_status()
    status_json = status_resp.json()

    # 2. Baixa o backup completo da configuração em memória (.conf)
    backup_resp = requests.get(
        f"{base_url}/api/v2/monitor/system/config/backup",
        headers=headers,
        params={"scope": "global"},
        verify=verify_ssl,
        timeout=timeout,
    )
    backup_resp.raise_for_status()
    raw_conf = backup_resp.text

    # 3. (Opcional) Coleta hit-count de políticas para enriquecer a auditoria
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
    return raw_conf, meta
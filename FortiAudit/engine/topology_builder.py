import io
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import pandas as pd


def _safe_id(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(text or "node"))
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"N_{cleaned}"
    return cleaned


def _safe_label(text: str) -> str:
    """Sanitiza textos para rótulos Mermaid v10/v11 evitando quebra de sintaxe."""
    s = str(text or "").strip()
    s = s.replace('"', "'")
    s = s.replace("#", "").replace(";", ",")
    s = s.replace("[", "(").replace("]", ")")
    s = s.replace("{", "(").replace("}", ")")
    s = s.replace("<", "&lt;").replace(">", "&gt;")
    return s


def build_mermaid_topology(
    parsed: dict,
    node_labels: dict[str, str] | None = None,
    hide_inactive: bool = True,
    hidden_nodes: list[str] | None = None,
) -> str:
    labels = node_labels or {}
    hidden = set(hidden_nodes or [])

    def _lbl(key: str, default: str) -> str:
        custom = labels.get(key)
        return _safe_label(custom if custom and str(custom).strip() else default)

    hostname = _lbl("__fw__", parsed.get("hostname", "FortiGate"))
    model = _safe_label(parsed.get("model", "FortiGate"))
    fw_ver = _safe_label(parsed.get("firmware_semver") or parsed.get("firmware", ""))
    fw_label = f"FortiGate: {hostname}<br/>{model}" + (f" ({fw_ver})" if fw_ver else "")

    lines = [
        "flowchart LR",
        f'    FW["{fw_label}"]',
        "    classDef fw fill:#1f3a5f,stroke:#0f172a,color:#ffffff,stroke-width:2px;",
        "    classDef wan fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;",
        "    classDef vlan fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;",
        "    classDef vip fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;",
        "    classDef vpn fill:#ede9fe,stroke:#7c3aed,color:#4c1d95,stroke-width:1.5px;",
        "    class FW fw;",
    ]

    wans = [
        i for i in parsed.get("interfaces", [])
        if i.get("role") == "wan"
        and (not hide_inactive or i.get("status") != "down")
        and i.get("name") not in hidden
    ]
    sdwan = parsed.get("sdwan", {})

    if sdwan.get("enabled") and sdwan.get("members"):
        members = [
            m for m in sdwan["members"]
            if m.get("interface") not in hidden
            and (
                not hide_inactive
                or next((i.get("status") != "down" for i in parsed.get("interfaces", []) if i.get("name") == m.get("interface")), True)
            )
        ]
        if members:
            lines.append('    subgraph SDWAN["SD-WAN / Links Externos"]')
            for idx, m in enumerate(members):
                if_name = m.get("interface", f"wan{idx + 1}")
                nid = f"WAN_{idx}_{_safe_id(if_name)}"
                iface_obj = next((i for i in parsed.get("interfaces", []) if i.get("name") == if_name), None)
                ip_txt = _safe_label(iface_obj["ip"] if iface_obj and iface_obj.get("ip") else "DHCP/PPPoE")
                display = _lbl(if_name, if_name)
                lines.append(f'        {nid}["{display}<br/>{ip_txt}"]:::wan')
                lines.append(f"        {nid} --> FW")
            lines.append("    end")
    elif wans:
        lines.append('    subgraph WAN["Links WAN"]')
        for idx, w in enumerate(wans):
            wname = w.get("name", f"wan{idx}")
            nid = f"WAN_{idx}_{_safe_id(wname)}"
            default_lbl = (
                f"{wname} ({w['alias']})" if w.get("alias") and w["alias"] != wname else wname
            )
            display = _lbl(wname, default_lbl)
            ip_txt = _safe_label(w.get("ip") or "DHCP/PPPoE")
            lines.append(f'        {nid}["{display}<br/>{ip_txt}"]:::wan')
            lines.append(f"        {nid} --> FW")
        lines.append("    end")

    vlans = [
        v for v in parsed.get("vlans", [])
        if (not hide_inactive or v.get("status") != "down") and v.get("name") not in hidden
    ]
    if vlans:
        lines.append('    subgraph VLANS["Segmentacao Interna - VLANs"]')
        for idx, v in enumerate(vlans[:20]):
            vkey = v.get("name", f"vl{idx}")
            nid = f"VL_{idx}_{_safe_id(vkey)}"
            vid = _safe_label(v.get("vlan_id", ""))
            alias = _lbl(vkey, v.get("alias") or vkey)
            cidr = _safe_label(v.get("cidr") or "N/D")
            lines.append(f'        {nid}["VLAN {vid} - {alias}<br/>{cidr}"]:::vlan')
            lines.append(f"        FW --> {nid}")
        lines.append("    end")

    vips = [vip for vip in parsed.get("vips", []) if vip.get("name") not in hidden]
    if vips:
        lines.append('    subgraph VIPS["Servicos Publicados - VIPs"]')
        for idx, vip in enumerate(vips[:15]):
            vkey = vip.get("name", f"vip{idx}")
            nid = f"VIP_{idx}_{_safe_id(vkey)}"
            vname = _lbl(vkey, vkey)
            extip = _safe_label(vip.get("extip", "0.0.0.0"))
            mappedip = _safe_label(vip.get("mappedip", "0.0.0.0"))
            if vip.get("portforward") == "enable":
                port_info = f":{_safe_label(vip.get('extport', ''))} → {_safe_label(vip.get('mappedport', ''))}"
            else:
                port_info = " (NAT 1:1)"
            lines.append(f'        {nid}["{vname}<br/>{extip} → {mappedip}{port_info}"]:::vip')
            lines.append(f"        FW -.-> {nid}")
        lines.append("    end")

    vpns = [vpn for vpn in parsed.get("vpns_p1", []) if vpn.get("name") not in hidden]
    if vpns:
        lines.append('    subgraph VPNS["Tuneis IPsec VPN"]')
        for idx, vpn in enumerate(vpns[:12]):
            vkey = vpn.get("name", f"vpn{idx}")
            nid = f"VPN_{idx}_{_safe_id(vkey)}"
            vname = _lbl(vkey, vkey)
            remote = _safe_label(vpn.get("remote_gw") or vpn.get("remote-gw") or "Dialup")
            lines.append(f'        {nid}["IPsec: {vname}<br/>Peer: {remote}"]:::vpn')
            lines.append(f"        FW <--> {nid}")
        lines.append("    end")

    return "\n".join(lines)


def build_topology_png(
    parsed: dict,
    node_labels: dict[str, str] | None = None,
    hide_inactive: bool = True,
    hidden_nodes: list[str] | None = None,
) -> bytes:
    labels = node_labels or {}
    hidden = set(hidden_nodes or [])

    def _lbl(key: str, default: str) -> str:
        custom = labels.get(key)
        return str(custom).strip() if custom and str(custom).strip() else default

    wans = [
        i for i in parsed["interfaces"]
        if i["role"] == "wan"
        and (not hide_inactive or i["status"] != "down")
        and i["name"] not in hidden
    ][:8]
    vlans = [
        v for v in parsed["vlans"]
        if (not hide_inactive or v.get("status") != "down") and v["name"] not in hidden
    ][:14]
    vips = [v for v in parsed["vips"] if v["name"] not in hidden][:10]
    rows = max(len(wans), len(vlans) + len(vips), 4)
    fig_h = max(4.8, min(11.0, rows * 0.68 + 1.4))

    fig, ax = plt.subplots(figsize=(11.5, fig_h), dpi=160)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, rows + 1)
    ax.axis("off")

    fw_host = _lbl("__fw__", parsed["hostname"])
    ax.text(
        6.0,
        rows + 0.65,
        f"Topologia Lógica — {fw_host} ({parsed['model']} | {parsed['firmware']})",
        ha="center",
        va="center",
        fontsize=12,
        fontweight="bold",
        color="#1f3a5f",
    )

    def draw_box(x, y, w, h, text, fc, ec, tc="#0f172a", fs=8, bold=False):
        box = patches.FancyBboxPatch(
            (x, y - h / 2),
            w,
            h,
            boxstyle="round,pad=0.06,rounding_size=0.12",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.3,
        )
        ax.add_patch(box)
        ax.text(
            x + w / 2,
            y,
            text,
            ha="center",
            va="center",
            fontsize=fs,
            color=tc,
            fontweight="bold" if bold else "normal",
        )

    fw_y = (rows + 0.3) / 2
    sdwan_lbl = "SD-WAN Ativo" if parsed["sdwan"]["enabled"] else "Roteamento Estático"
    draw_box(
        4.45,
        fw_y,
        3.1,
        1.35,
        f"FORTIGATE\n{fw_host}\n{parsed['model']}\n({sdwan_lbl})",
        fc="#1f3a5f",
        ec="#0f172a",
        tc="#ffffff",
        fs=8.5,
        bold=True,
    )

    if wans:
        step_l = (rows - 0.3) / len(wans)
        for idx, w in enumerate(wans):
            y = rows - 0.3 - idx * step_l - step_l / 2
            w_lbl = _lbl(w["name"], f"{w['name']} ({w['alias'][:18]})")
            draw_box(0.25, y, 3.1, 0.56, f"{w_lbl[:28]}\n{w['ip']}", fc="#e0f2fe", ec="#0284c7", fs=7.5)
            ax.annotate("", xy=(4.42, fw_y), xytext=(3.4, y), arrowprops=dict(arrowstyle="->", color="#0284c7", lw=1.2))
    else:
        draw_box(0.25, fw_y, 3.1, 0.6, "Sem WAN detectada", fc="#f1f5f9", ec="#94a3b8", fs=8)

    right_items = [("vlan", f"VLAN {v['vlan_id']} | {_lbl(v['name'], v['alias'])[:20]}\n{v['cidr']}") for v in vlans]
    for vip in vips:
        pf = f":{vip['extport']}->{vip['mappedport']}" if vip["portforward"] == "enable" else " (NAT 1:1)"
        right_items.append(("vip", f"VIP {_lbl(vip['name'], vip['name'])[:18]}\n{vip['mappedip']}{pf}"))

    if right_items:
        step_r = (rows - 0.3) / len(right_items)
        for idx, (kind, lbl) in enumerate(right_items):
            y = rows - 0.3 - idx * step_r - step_r / 2
            if kind == "vlan":
                draw_box(8.55, y, 3.2, 0.52, lbl, fc="#dcfce7", ec="#16a34a", fs=7.3)
                ax.annotate("", xy=(8.5, y), xytext=(7.6, fw_y), arrowprops=dict(arrowstyle="->", color="#16a34a", lw=1.1))
            else:
                draw_box(8.55, y, 3.2, 0.52, lbl, fc="#fef3c7", ec="#d97706", fs=7.3)
                ax.annotate("", xy=(8.5, y), xytext=(7.6, fw_y), arrowprops=dict(arrowstyle="->", color="#d97706", lw=1.1, ls="--"))
    else:
        draw_box(8.55, fw_y, 3.2, 0.6, "Sem VLANs/VIPs no dump", fc="#f1f5f9", ec="#94a3b8", fs=8)

    buf = io.BytesIO()
    plt.tight_layout()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def build_inter_vlan_matrix(parsed: dict) -> pd.DataFrame:
    vlan_names = [v["name"] for v in parsed["vlans"]]
    if not vlan_names:
        return pd.DataFrame()

    matrix = {src: {dst: "—" if src == dst else "Deny (Implícito)" for dst in vlan_names} for src in vlan_names}
    for p in parsed["policies"]:
        if p["status"] != "enable":
            continue
        srcs = vlan_names if "any" in [x.lower() for x in p["srcintf"]] else [s for s in p["srcintf"] if s in vlan_names]
        dsts = vlan_names if "any" in [x.lower() for x in p["dstintf"]] else [d for d in p["dstintf"] if d in vlan_names]
        for s in srcs:
            for d in dsts:
                if s == d:
                    continue
                svc_txt = ", ".join(p["service"][:2]) + ("..." if len(p["service"]) > 2 else "")
                label = f"{p['action'].upper()} #{p['id']} ({svc_txt})"
                matrix[s][d] = label if matrix[s][d] == "Deny (Implícito)" else f"{matrix[s][d]} | {label}"

    df = pd.DataFrame.from_dict(matrix, orient="index")
    df.index.name = "Origem \\ Destino"
    return df
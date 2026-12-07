import io
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import pandas as pd


def _safe_id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", text)


def build_mermaid_topology(parsed: dict) -> str:
    fw_label = f"{parsed['hostname']}\\n({parsed['model']})"
    lines = ["flowchart LR", f'    FW["🛡️ {fw_label}"]', "    style FW fill:#1f3a5f,stroke:#0f172a,color:#ffffff,stroke-width:2px"]

    wans = [i for i in parsed["interfaces"] if i["role"] == "wan" and i["status"] != "down"]
    if parsed["sdwan"]["enabled"] and parsed["sdwan"]["members"]:
        lines.append('    subgraph SDWAN["🌐 SD-WAN / Links Externos"]')
        for m in parsed["sdwan"]["members"]:
            nid = f"WAN_{_safe_id(m['interface'])}"
            iface_obj = next((i for i in parsed["interfaces"] if i["name"] == m["interface"]), None)
            ip_txt = iface_obj["ip"] if iface_obj else "DHCP/PPPoE"
            lines.append(f'        {nid}["{m["interface"]}\\n{ip_txt}"]')
            lines.append(f"        {nid} --> FW")
        lines.append("    end")
    elif wans:
        lines.append('    subgraph WAN["🌐 Links WAN"]')
        for w in wans:
            nid = f"WAN_{_safe_id(w['name'])}"
            lines.append(f'        {nid}["{w["name"]} ({w["alias"]})\\n{w["ip"]}"]')
            lines.append(f"        {nid} --> FW")
        lines.append("    end")

    if parsed["vlans"]:
        lines.append('    subgraph VLANS["🏢 Segmentação Interna (VLANs)"]')
        for v in parsed["vlans"][:20]:
            nid = f"VL_{v['vlan_id']}_{_safe_id(v['name'])}"
            lines.append(f'        {nid}["VLAN {v["vlan_id"]} - {v["alias"]}\\n{v["cidr"]}"]')
            lines.append(f"        FW --> {nid}")
        lines.append("    end")

    if parsed["vips"]:
        lines.append('    subgraph VIPS["🔀 Serviços Publicados (VIPs)"]')
        for idx, vip in enumerate(parsed["vips"][:15]):
            nid = f"VIP_{idx}_{_safe_id(vip['name'])}"
            port_info = f":{vip['extport']}->{vip['mappedport']}" if vip["portforward"] == "enable" else " (NAT 1:1)"
            lines.append(f'        {nid}["{vip["name"]}\\n{vip["extip"]} -> {vip["mappedip"]}{port_info}"]')
            lines.append(f"        FW -.-> {nid}")
        lines.append("    end")

    return "\n".join(lines)


def build_topology_png(parsed: dict) -> bytes:
    wans = [i for i in parsed["interfaces"] if i["role"] == "wan" and i["status"] != "down"][:8]
    vlans = parsed["vlans"][:14]
    vips = parsed["vips"][:10]
    rows = max(len(wans), len(vlans) + len(vips), 4)
    fig_h = max(4.8, min(11.0, rows * 0.68 + 1.4))

    fig, ax = plt.subplots(figsize=(11.5, fig_h), dpi=160)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, rows + 1)
    ax.axis("off")

    ax.text(6.0, rows + 0.65, f"Topologia Lógica — {parsed['hostname']} ({parsed['model']} | {parsed['firmware']})",
            ha="center", va="center", fontsize=12, fontweight="bold", color="#1f3a5f")

    def draw_box(x, y, w, h, text, fc, ec, tc="#0f172a", fs=8, bold=False):
        box = patches.FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0.06,rounding_size=0.12", facecolor=fc, edgecolor=ec, linewidth=1.3)
        ax.add_patch(box)
        ax.text(x + w / 2, y, text, ha="center", va="center", fontsize=fs, color=tc, fontweight="bold" if bold else "normal")

    fw_y = (rows + 0.3) / 2
    sdwan_lbl = "SD-WAN Ativo" if parsed["sdwan"]["enabled"] else "Roteamento Estático"
    draw_box(4.45, fw_y, 3.1, 1.35, f"FORTIGATE\n{parsed['hostname']}\n{parsed['model']}\n({sdwan_lbl})", fc="#1f3a5f", ec="#0f172a", tc="#ffffff", fs=8.5, bold=True)

    if wans:
        step_l = (rows - 0.3) / len(wans)
        for idx, w in enumerate(wans):
            y = rows - 0.3 - idx * step_l - step_l / 2
            draw_box(0.25, y, 3.1, 0.56, f"{w['name']} ({w['alias'][:18]})\n{w['ip']}", fc="#e0f2fe", ec="#0284c7", fs=7.5)
            ax.annotate("", xy=(4.42, fw_y), xytext=(3.4, y), arrowprops=dict(arrowstyle="->", color="#0284c7", lw=1.2))
    else:
        draw_box(0.25, fw_y, 3.1, 0.6, "Sem WAN detectada", fc="#f1f5f9", ec="#94a3b8", fs=8)

    right_items = [("vlan", f"VLAN {v['vlan_id']} | {v['alias'][:20]}\n{v['cidr']}") for v in vlans]
    for vip in vips:
        pf = f":{vip['extport']}->{vip['mappedport']}" if vip["portforward"] == "enable" else " (NAT 1:1)"
        right_items.append(("vip", f"VIP {vip['name'][:18]}\n{vip['mappedip']}{pf}"))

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
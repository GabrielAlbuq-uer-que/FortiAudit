// Wrapper padronizado para chamadas HTTP locais (GET/POST/PATCH/DELETE + blob downloads)

async function parseError(res) {
  let detail = `Erro HTTP ${res.status}`;
  try {
    const json = await res.json();
    if (typeof json.detail === "string") {
      detail = json.detail;
    } else if (Array.isArray(json.detail)) {
      detail = json.detail.map((e) => e.msg || JSON.stringify(e)).join("; ");
    }
  } catch (_) {}
  return new Error(detail);
}

export async function apiRequest(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) throw await parseError(res);
  return res;
}

export async function apiGet(url) {
  const res = await apiRequest(url, { method: "GET" });
  return res.json();
}

export async function apiPost(url, body = {}) {
  const res = await apiRequest(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

export async function apiPatch(url, body = {}) {
  const res = await apiRequest(url, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

export async function apiDelete(url) {
  const res = await apiRequest(url, { method: "DELETE" });
  return res.json();
}

export async function apiUpload(url, formData) {
  const res = await apiRequest(url, { method: "POST", body: formData });
  return res.json();
}

export async function apiDownloadBlob(url, options = {}) {
  const res = await apiRequest(url, options);
  const disp = res.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : "fortiaudit_export";
  const blob = await res.blob();
  return { blob, filename };
}

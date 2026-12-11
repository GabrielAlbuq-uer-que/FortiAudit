// Store reativo pub/sub para o workspace FortiAudit v3

const state = {
  clients: [],
  activeClientId: null,
  audits: [],
  activeAuditId: null,
  auditData: null,
  activeView: "clients",
  cveDb: null,
  health: null,
};

const listeners = new Set();

export const store = {
  getState() {
    return state;
  },

  setState(patch) {
    Object.assign(state, patch);
    listeners.forEach((fn) => {
      try {
        fn(state);
      } catch (err) {
        console.error("[FortiAudit Store] Listener error:", err);
      }
    });
  },

  subscribe(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },

  setAuditData(payload) {
    if (!payload) {
      this.setState({ activeAuditId: null, auditData: null });
      return;
    }
    this.setState({
      activeAuditId: payload.audit_id,
      activeClientId: payload.client_id,
      auditData: payload,
    });
  },
};

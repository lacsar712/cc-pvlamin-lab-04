window.PV = {
  tokenKey: "pvlamin_token",
  getToken() { try { return sessionStorage.getItem(this.tokenKey) || ""; } catch (_) { return ""; } },
  setToken(token) {
    try {
      if (token) sessionStorage.setItem(this.tokenKey, token);
      else sessionStorage.removeItem(this.tokenKey);
    } catch (_) {}
  },
  headers(extra) {
    const h = Object.assign({}, extra || {});
    const token = this.getToken();
    if (token) h["X-Pvlamin-Token"] = token;
    return h;
  },
  wireChrome() {
    const btn = document.getElementById("btn-logout");
    if (btn && !btn.dataset.bound) {
      btn.dataset.bound = "1";
      btn.onclick = async () => {
        try { await this.post("/api/logout", {}); } catch (_) {}
        this.setToken("");
        location.href = "/login";
      };
    }
  },
  async boot(title) {
    this.wireChrome();
    let me = null;
    try { me = await this.get("/api/me"); } catch (_) { me = null; }
    if (!me || !me.user) { location.href = "/login"; return; }
    const banner = document.getElementById("session-banner");
    if (banner) banner.textContent = me.user.username + " · " + me.user.role + (title ? " · " + title : "");
    if (me.user.role !== "dispatcher") {
      document.querySelectorAll("[data-write-only]").forEach((el) => {
        el.style.opacity = .5;
        el.querySelectorAll("input,button,select").forEach(i => i.disabled = true);
      });
    }
    this.renderChainHint();
  },
  renderChainHint() {
    const box = document.getElementById("triage-hint");
    if (!box) return;
    this.get("/api/gate/triage").then((data) => {
      if (!data.items || !data.items.length) {
        box.innerHTML = '<span class="chip ok">当前无阻断提示</span>';
        return;
      }
      box.innerHTML = `<p class="muted">共 ${data.count} 条</p><ul>` +
        data.items.slice(0, 12).map(i => `<li><span class="chip warn">${i.kind}</span> ${i.ref} · ${i.text}</li>`).join("") +
        "</ul>";
    }).catch((e) => { box.textContent = e.message || String(e); });
  },
  renderReadiness(el, readiness) {
    if (!el || !readiness) return;
    el.innerHTML = `<p>${readiness.summary_zh || ""}</p>` + (readiness.checks || []).map(c =>
      `<div class="chip ${c.ok ? "ok" : "warn"}">${c.title}: ${c.ok ? "可继续" : "阻断"}</div> <span class="muted">${c.detail}</span><br/>`
    ).join("");
  },
  async get(url) {
    const r = await fetch(url, { credentials: "same-origin", headers: this.headers() });
    if (r.status === 401) { this.setToken(""); location.href = "/login"; throw new Error("未登录"); }
    return r.json();
  },
  async post(url, body) {
    const r = await fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: this.headers({ "Content-Type": "application/json" }),
      body: JSON.stringify(body || {})
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
    return data;
  },
  async api(method, url, body) {
    if (method === "GET") return this.get(url);
    const data = await this.post(url, body);
    if (data.token) this.setToken(data.token);
    return data;
  },
  renderTable(el, rows, prefer) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">暂无数据</p>"; return; }
    const keys = prefer && prefer.length ? [...new Set([...prefer, ...Object.keys(rows[0])])] : Object.keys(rows[0]);
    el.innerHTML = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") + "</tr></thead><tbody>" +
      rows.map(r => "<tr>" + keys.map(k => `<td>${r[k] ?? ""}</td>`).join("") + "</tr>").join("") + "</tbody></table>";
  },
  flash(msg, err) {
    const bar = document.getElementById("flash-bar");
    if (!bar) { alert(msg); return; }
    bar.classList.remove("hidden");
    bar.classList.toggle("err", !!err);
    bar.textContent = String(msg && msg.message ? msg.message : msg);
  },
  /* ---- CHAM-OPEN-VAC 腔门门闩共享组件 ---- */
  gateLamp(card) {
    const occupied = card && card.occupied === true;
    const cls = occupied ? "lamp occupied" : "lamp closed";
    const txt = occupied ? "腔门占用未灭 · 未结案" : "腔门已灭 · 已结案";
    return `<span class="${cls}"><span class="dot"></span>${txt}</span>`;
  },
  gateBlockers(card) {
    const bs = (card && card.blockers) || [];
    if (!bs.length) return '<div class="gate-note ok">CHAM-OPEN-VAC：门闩放行，正式真空写口开放</div>';
    return bs.map(t => `<div class="gate-note">${t}</div>`).join("");
  },
  async renderChamberCard(el, batchNo) {
    if (!el || !batchNo) return;
    const card = await this.get("/api/gate/chamber-card?batch_no=" + encodeURIComponent(batchNo));
    el.innerHTML =
      `<p>${this.gateLamp(card)} <span class="badge formal">正式真空 ${card.formal_vacuum_count}</span>` +
      `<span class="badge shadow">影子段票 ${card.shadow_ticket_count}</span></p>` +
      this.gateBlockers(card) +
      (card.shadow_tickets || []).map(t =>
        `<span class="ticket-tag">${t.track} · ${t.vac_no} · ${t.lifecycle}</span>`).join("");
  },
  async renderVacuumMirror(el) {
    if (!el) return;
    const [sum, shadow] = await Promise.all([
      this.get("/api/vacuums/summary"),
      this.get("/api/gate/shadow-tickets")
    ]);
    const items = shadow.items || [];
    const pending = items.filter(t => t.archived === 0);
    const archived = items.filter(t => t.archived === 1);
    el.innerHTML = '<div class="mirror">' +
      `<div class="lane"><h3>正式真空段（vacuum_segment 主表）</h3>
         <span class="badge formal">正式计数 ${sum.formal_total ?? sum.total}</span>
         <p class="muted">未结案批零增；影子票不计入</p></div>` +
      `<div class="lane"><h3>候审影子分镜 · 待归档</h3>
         <span class="badge shadow">pending ${pending.length}</span>
         <div>${pending.map(t => `<span class="ticket-tag">${t.track} · ${t.batch_no} · ${t.vac_no}</span>`).join("") || '<span class="muted">无</span>'}</div></div>` +
      `<div class="lane"><h3>影子只读归档（结案沉档）</h3>
         <span class="badge shadow">archived ${archived.length}</span>
         <div>${archived.slice(0, 12).map(t => `<span class="ticket-tag">${t.track} · ${t.batch_no}</span>`).join("") || '<span class="muted">无</span>'}</div></div>` +
      '</div>';
  },
  async renderCurePipeline(el) {
    if (!el) return;
    const pipe = await this.get("/api/gate/cure-pipeline");
    const rows = (pipe.rows || []).map(r => {
      const state = r.can_enter_cure
        ? '<span class="go">可进温区</span>'
        : '<span class="hold">腔门挡下 · 禁假绿</span>';
      const reasons = (r.reasons || []).map(x => `<div class="muted">${x}</div>`).join("");
      return `<div class="pipeline-row">
        <strong>${r.batch_no}</strong>
        <span class="muted">[${r.batch_status}]</span>
        <span class="badge formal">正式真空 ${r.formal_vacuum_count}</span>
        <span class="badge shadow">影子 ${r.shadow_ticket_count}</span>
        ${state}${reasons}
      </div>`;
    }).join("");
    el.innerHTML = `<p class="muted">读引用：${pipe.read_source}（结案前后同一套，禁混用）</p>` + rows;
  }
};
PV.wireChrome();

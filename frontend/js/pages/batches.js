/* 光伏层压台 · 层压批 */
(function () {
  const api = "/api/batches";
  const title = "层压批";
  async function refresh() {
    const rows = await PV.get(api);
    PV.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await PV.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    // 腔门占用塔：表内逐批亮灯，未结案常亮占用
    const gate = document.getElementById("chamber-lamp-row");
    if (gate) {
      const items = rows.items || [];
      gate.innerHTML = items.slice(0, 12).map(r => {
        const occupied = r.status !== "已完成";
        return `<span class="lamp ${occupied ? "occupied" : "closed"}" title="${r.batch_no} · ${r.status}">
          <span class="dot"></span>${r.batch_no}</span>`;
      }).join("") || '<span class="muted">暂无层压批</span>';
    }
  }
  function bind() {
    PV.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => PV.flash(e, true));
    const btnChamber = document.getElementById("btn-chamber");
    if (btnChamber) {
      btnChamber.onclick = () => {
        const bn = document.getElementById("chamber-batch").value.trim();
        PV.renderChamberCard(document.getElementById("chamber-card"), bn)
          .catch((e) => PV.flash(e, true));
      };
    }
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await PV.post(api, body);
        PV.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { PV.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await PV.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        PV.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { PV.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await PV.boot(title); await refresh(); }
      catch (e) { PV.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();

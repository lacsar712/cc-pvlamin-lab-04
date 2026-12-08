/* 光伏层压台 · EL检测 */
(function () {
  const api = "/api/els";
  const title = "EL检测";
  async function refresh() {
    const rows = await PV.get(api);
    PV.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await PV.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    // EL 门闩提示与固化水线同口径，未结案批不可挂靠
    const hint = document.getElementById("el-gate-hint");
    if (hint) {
      try {
        const pipe = await PV.get("/api/gate/cure-pipeline");
        const blocked = (pipe.rows || []).filter(r => !r.can_enter_cure);
        hint.innerHTML = `同口径待挡批 <span class="badge shadow">${blocked.length}</span>：` +
          blocked.slice(0, 8).map(r => `<span class="ticket-tag">${r.batch_no}</span>`).join("");
      } catch (_) { /* 保留静态提示 */ }
    }
  }
  function bind() {
    PV.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => PV.flash(e, true));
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

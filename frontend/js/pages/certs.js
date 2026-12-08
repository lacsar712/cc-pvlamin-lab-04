/* 光伏层压台 · 出厂层压签 */
(function () {
  const api = "/api/certs";
  const title = "出厂层压签";
  async function refresh() {
    const rows = await PV.get(api);
    PV.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await PV.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function bind() {
    PV.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => PV.flash(e, true));
    const btnLineage = document.getElementById("btn-lineage");
    if (btnLineage) {
      btnLineage.onclick = async () => {
        try {
          const bn = document.getElementById("lineage-batch").value.trim();
          const link = await PV.get("/api/gate/lineage?batch_no=" + encodeURIComponent(bn));
          const lamp = PV.gateLamp({ occupied: !link.closed });
          document.getElementById("lineage-out").innerHTML =
            `<p>${lamp}</p>` +
            `<p>读引用：<code>${link.read_source}</code></p>` +
            `<p>正式真空段主边：<span class="badge formal">${(link.formal_vacuums || []).length}</span> ` +
            (link.formal_vacuums || []).map(v => `<span class="ticket-tag">${v.vac_no} · ${v.status}</span>`).join("") + `</p>` +
            `<p>影子段票（只读归档，不回流）：<span class="badge shadow">${link.shadow_ticket_count}</span></p>` +
            `<pre class="mono">${JSON.stringify(link, null, 2)}</pre>`;
        } catch (ex) { PV.flash(ex, true); }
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

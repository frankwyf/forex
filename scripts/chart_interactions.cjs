// Chrome DevTools smoke checks against the disposable local demo server.
const { setTimeout: sleep } = require("node:timers/promises");

async function main() {
  const [port, base] = process.argv.slice(2);
  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const ws = new WebSocket(pages.find(p => p.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    if (!pending.has(message.id)) return;
    const [resolve, reject] = pending.get(message.id);
    pending.delete(message.id);
    if (message.error) reject(new Error(message.error.message));
    else resolve(message.result);
  });
  const send = (method, params) => new Promise((resolve, reject) => {
    const next = ++id;
    pending.set(next, [resolve, reject]);
    ws.send(JSON.stringify({ id: next, method, params }));
  });
  const evaluate = async expression => {
    const response = await send("Runtime.evaluate", {
      expression, returnByValue: true, awaitPromise: true,
    });
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.text);
    return response.result.value;
  };
  try {
    for (const page of ["history", "recent"]) {
      await send("Page.navigate", { url: `${base}/visual/${page}/` });
      let ready = false;
      for (let i = 0; i < 100; i++) {
        await sleep(100);
        try {
          ready = await evaluate(`Boolean(location.pathname === '/visual/${page}/' && window.chartInstance && document.querySelector('canvas'))`);
        } catch {}
        if (ready) break;
      }
      if (!ready) throw new Error(`${page} did not render`);
      const result = await evaluate(`(() => {
        const option = chartInstance.getOption();
        const series = option.series.map(s => s.name);
        chartInstance.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: 0 });
        chartInstance.dispatchAction({ type: 'dataZoom', start: 10, end: 80 });
        return { series, tooltip: option.tooltip[0].trigger, zoom: chartInstance.getOption().dataZoom[0].start };
      })()`);
      if (result.series.join(",") !== "Open,High,Low,Close" || result.tooltip !== "axis" || result.zoom !== 10)
        throw new Error(`${page} interaction failed: ${JSON.stringify(result)}`);
      const errorState = await evaluate(`(async () => {
        const original = window.fetch;
        window.fetch = async () => ({ ok: false, json: async () => ({ error: 'Synthetic error' }) });
        try {
          loadChart();
          await new Promise(resolve => setTimeout(resolve, 100));
          return document.getElementById('chart-status').textContent;
        } finally { window.fetch = original; }
      })()`);
      if (errorState !== "Synthetic error") throw new Error(`${page} error state failed`);
      console.log(`${page}: OHLC, tooltip, zoom and synthetic error verified`);
    }
  } finally {
    ws.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });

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
      if (page === "recent") {
        await evaluate("loadChart()");
        await send("Emulation.setDeviceMetricsOverride", {width: 390, height: 844, deviceScaleFactor: 1, mobile: false});
        const narrow = await evaluate(`(() => {
          const button = document.querySelector('[data-question="failure"]');
          button.focus(); button.click();
          return {focused: document.activeElement === button,
            answer: document.getElementById('evidence-answer').textContent,
            width: document.documentElement.scrollWidth, viewport: window.innerWidth};
        })()`);
        if (!narrow.focused || !narrow.answer.includes('failed') || narrow.width > narrow.viewport)
          throw new Error('Narrow screen or failure explanation failed: ' + JSON.stringify(narrow));
        await send("Emulation.clearDeviceMetricsOverride");
        const race = await evaluate(`(async () => {
          const original = window.fetch;
          const symbol = document.getElementById('symbol');
          const choices = [...symbol.options];
          if (choices.length < 2) throw new Error('Two symbols required');
          let release;
          const first = new Promise(resolve => { release = resolve; });
          let calls = 0;
          const actual = original.bind(window);
          window.fetch = (...args) => ++calls === 1 ? first : actual(...args);
          try {
            symbol.value = choices[0].value;
            const older = loadChart();
            symbol.value = choices[1].value;
            await loadChart();
            release({ok: false, json: async () => ({error: 'Obsolete failure'})});
            await older;
            const button = document.querySelector('[data-question="change"]');
            button.focus();
            button.click();
            return {symbol: currentEvidence.symbol, selected: symbol.value,
              status: document.getElementById('chart-status').textContent,
              answer: document.getElementById('evidence-answer').textContent,
              focused: document.activeElement === button};
          } finally { window.fetch = original; }
        })()`);
        if (race.symbol !== race.selected || race.status !== 'Chart loaded' || !race.answer || !race.focused)
          throw new Error('Recent evidence race or keyboard interaction failed');
      }
      console.log(`${page}: OHLC, tooltip, zoom and synthetic error verified`);
    }
  } finally {
    ws.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });

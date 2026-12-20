"""Compare the tracked ECharts baseline and current bundle using synthetic data."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

ROOT = Path(__file__).resolve().parent.parent

CHART = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<div id="chart" style="width:800px;height:400px"></div>
<script src="BUNDLE"></script>
<script>
const chart = echarts.init(document.getElementById('chart'), null, {width:800,height:400});
chart.setOption({
  animation:false, title:{text:'Synthetic OHLC comparison',left:'3%',top:'2%'},
  tooltip:{trigger:'axis',axisPointer:{type:'cross'}},
  legend:{top:'2%',right:'5%'}, xAxis:{type:'category',data:['00:00','00:02','00:04','00:06','00:08']},
  yAxis:{type:'value',scale:true}, dataZoom:[{type:'slider',bottom:'3%'},{type:'inside'}],
  series:['Open','High','Low','Close'].map((name,i) => ({
    name,type:'line',showSymbol:false,data:[1,1.2,1.1,1.3,1.25].map(v => v + i * .02)
  }))
});
window.ready = true;
</script></body></html>"""

COMPARE = """<!doctype html><html><body>
<style>body{font:14px sans-serif} .labels{display:flex} .labels b{width:848px}</style>
<div class="labels"><b>Baseline ECharts 5.6.0</b><b>Candidate ECharts 6.1.0</b></div>
<iframe id="old" src="old.html" width="840" height="440"></iframe>
<iframe id="new" src="new.html" width="840" height="440"></iframe>
<pre id="result">waiting</pre><script>
window.addEventListener('load', () => {
  try {
    const frames = ['old','new'].map(id => document.getElementById(id).contentWindow);
    if (!frames.every(f => f.ready)) throw Error('Chart initialization failed');
    const pixels = frames.map(f => {
      const canvas = f.document.querySelector('canvas');
      const ctx = canvas.getContext('2d');
      return ctx.getImageData(0,0,canvas.width,canvas.height).data;
    });
    if (pixels[0].length !== pixels[1].length) throw Error('Canvas dimensions differ');
    let changed=0, visible=0;
    for (let i=0;i<pixels[0].length;i+=4) {
      if (pixels[0][i+3] || pixels[1][i+3]) visible++;
      if ([0,1,2,3].some(j => Math.abs(pixels[0][i+j]-pixels[1][i+j]) > 8)) changed++;
    }
    if (!visible) throw Error('Both charts are blank');
    document.getElementById('result').textContent = JSON.stringify({
      status:'rendered', changed_pixels:changed, visible_pixels:visible,
      versions:frames.map(f => f.echarts.version)
    });
  } catch (error) {
    document.getElementById('result').textContent = JSON.stringify({status:'failed',error:String(error)});
  }
});
</script></body></html>"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def compare(chrome, baseline, screenshot=None):
    if not re.fullmatch(r"[0-9a-f]{7,40}", baseline):
        raise ValueError("Baseline must be a Git commit SHA")
    old = subprocess.check_output(["git", "show", f"{baseline}:static/js/echarts.min.js"], cwd=ROOT)
    with TemporaryDirectory(prefix="forex-chart-compare-") as temp:
        root = Path(temp)
        (root / "old.js").write_bytes(old)
        (root / "new.js").write_bytes((ROOT / "static/js/echarts.min.js").read_bytes())
        for name in ("old", "new"):
            (root / f"{name}.html").write_text(CHART.replace("BUNDLE", f"{name}.js"), encoding="utf-8")
        (root / "index.html").write_text(COMPARE, encoding="utf-8")
        handler = partial(QuietHandler, directory=temp)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/index.html"
                result = subprocess.run([
                    chrome, "--headless", "--disable-gpu", "--disable-background-networking",
                    "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                    f"--user-data-dir={root}/profile", f"--disk-cache-dir={root}/cache",
                    "--virtual-time-budget=5000", "--dump-dom", url,
                ], capture_output=True, text=True, check=True, timeout=45)
                if screenshot:
                    screenshot = Path(screenshot).resolve()
                    screenshot.parent.mkdir(parents=True, exist_ok=True)
                    subprocess.run([
                        chrome, "--headless", "--disable-gpu", "--disable-background-networking",
                        "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                        f"--user-data-dir={root}/screenshot-profile",
                        f"--disk-cache-dir={root}/screenshot-cache", "--window-size=1720,550",
                        "--virtual-time-budget=5000", f"--screenshot={screenshot}", url,
                    ], capture_output=True, check=True, timeout=45)
            finally:
                server.shutdown()
                thread.join(timeout=5)
        match = re.search(r'<pre id="result">(.*?)</pre>', result.stdout)
        if not match:
            raise RuntimeError("Chrome did not return comparison results")
        report = json.loads(match.group(1))
        if report["status"] != "rendered":
            raise RuntimeError(report.get("error", "Comparison failed"))
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--baseline", default="01bd697")
    parser.add_argument("--screenshot", help="Optional output path for the side-by-side image")
    args = parser.parse_args()
    print(json.dumps(compare(args.chrome, args.baseline, args.screenshot), indent=2))

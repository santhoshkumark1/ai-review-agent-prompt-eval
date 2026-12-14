"""Capture README screenshots at laptop size (1600x900), one section per image.

Needs the app running (`make app`, default http://localhost:8501) and Google Chrome installed.

    python docs/take_screenshots.py --url http://localhost:8501

Drives headless Chrome through the DevTools protocol, so no extra packages are needed beyond `websockets`
(installed with uvicorn[standard]).
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

OUT = Path(__file__).resolve().parent.parent / "screenshots"
W, H = 1600, 900
CHROME_PATHS = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium"]

# JS helpers run in the page
CLICK_TEXT = """(sel, text) => { const el = [...document.querySelectorAll(sel)].find(e => e.innerText.trim().startsWith(text));
  if (el) { el.click(); return true } return false }"""
SCROLL_TO = """(sel, text, offset) => { const el = [...document.querySelectorAll(sel)].find(e => e.innerText.trim().startsWith(text));
  const box = document.querySelector('[data-testid="stMain"]') || document.scrollingElement;
  if (!el) return false; const y = el.getBoundingClientRect().top + box.scrollTop - offset; box.scrollTo(0, y);
  document.scrollingElement.scrollTo(0, y); return true }"""
SCROLL_TOP = """() => { const box = document.querySelector('[data-testid="stMain"]'); if (box) box.scrollTo(0, 0);
  document.scrollingElement.scrollTo(0, 0); return true }"""


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def send(self, method, **params):
        self.n += 1
        mid = self.n
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == mid:
                return msg.get("result", {})

    async def js(self, fn: str, *args):
        expr = f"({fn})(...{json.dumps(list(args))})"
        r = await self.send("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    async def wait_for(self, text: str, timeout: float = 30):
        end = time.time() + timeout
        while time.time() < end:
            if await self.js("(t) => document.body.innerText.includes(t)", text):
                running = await self.js("() => !!document.querySelector('[data-testid=\"stStatusWidget\"]')")
                if not running:
                    return
            await asyncio.sleep(0.4)
        raise TimeoutError(text)

    async def goto(self, url: str, ready_text: str):
        await self.send("Page.navigate", url=url)
        await asyncio.sleep(1.5)
        await self.wait_for(ready_text)
        await asyncio.sleep(1.5)  # let charts and fonts settle

    async def shot(self, name: str):
        await asyncio.sleep(0.8)
        data = await self.send("Page.captureScreenshot", format="png", clip={"x": 0, "y": 0, "width": W, "height": H, "scale": 1})
        (OUT / name).write_bytes(base64.b64decode(data["data"]))
        print("saved", name)


async def run(base: str):
    OUT.mkdir(exist_ok=True)
    chrome = next((p for p in CHROME_PATHS if Path(p).exists() or shutil.which(p)), None)
    if not chrome:
        raise SystemExit("Chrome not found")
    profile = tempfile.mkdtemp()
    proc = subprocess.Popen([chrome, "--headless=new", "--remote-debugging-port=9333", f"--user-data-dir={profile}",  # noqa: S603
                             f"--window-size={W},{H}", "--hide-scrollbars", "--force-device-scale-factor=1", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                targets = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json").read())  # noqa: S310
                ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
                break
            except (OSError, StopIteration):
                await asyncio.sleep(0.2)
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            p = Page(ws)
            await p.send("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)

            # 1-5: review of a complex dev case
            await p.goto(f"{base}/?case=dev_20&run=1", "approve or reject in Findings")
            await p.shot("01_review_overview.png")
            await p.js(SCROLL_TO, "[role=tab]", "Document comparison", 250)
            await p.shot("02_document_comparison.png")
            await p.js(CLICK_TEXT, "[role=tab]", "Findings")
            await asyncio.sleep(1.2)
            await p.js(SCROLL_TO, "[role=tab]", "Findings", 20)
            await p.shot("03_findings_and_approval.png")
            await p.js(CLICK_TEXT, "button", "Approve")
            await asyncio.sleep(2)
            await p.js(CLICK_TEXT, "[role=tab]", "Corrected document")
            await asyncio.sleep(1.2)
            await p.js(SCROLL_TO, "[role=tab]", "Corrected document", 20)
            await p.shot("04_corrected_document_diff.png")
            await p.js(CLICK_TEXT, "[role=tab]", "Report")
            await asyncio.sleep(1.2)
            await p.js(SCROLL_TO, "[role=tab]", "Report", 20)
            await p.shot("05_report_downloads.png")

            # 6-8: evaluation dashboard
            await p.goto(f"{base}/Evaluation_Dashboard", "Comparison table")
            await p.shot("06_eval_dashboard.png")
            await p.js(SCROLL_TO, "h3", "Comparison table", 20)
            await p.shot("07_eval_comparison_charts.png")
            await p.js(SCROLL_TO, "h3", "Failed cases", 20)
            await p.shot("08_eval_failed_cases.png")

            # 9: prompt versions
            await p.goto(f"{base}/Prompt_Versions", "Overview")
            await p.js(SCROLL_TO, "h3", "Overview", 20)
            await p.shot("09_prompt_versions.png")
    finally:
        proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    asyncio.run(run(ap.parse_args().url.rstrip("/")))

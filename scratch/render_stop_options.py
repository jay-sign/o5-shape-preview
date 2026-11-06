import asyncio
from playwright.async_api import async_playwright

HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
:root {
  --bg: #121211;
  --panel: #171615;
  --line: #262523;
  --tx: #eceae6;
  --soft: #98948b;
  --mut: #686560;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
body {
  background: #0d0d0c;
  color: var(--tx);
  font-family: var(--sans);
  padding: 40px;
  display: flex;
  flex-direction: column;
  gap: 30px;
}
.row {
  display: flex;
  align-items: center;
  gap: 24px;
}
.label {
  width: 220px;
  font-size: 13px;
  color: var(--soft);
}
.bar {
  display: flex;
  align-items: center;
  gap: 8px;
  background: rgba(23, 22, 21, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 28px;
  padding: 6px 6px 6px 14px;
  width: 500px;
  box-shadow: 0 4px 20px rgba(0,0,0,0.4);
}
.input-dummy {
  flex: 1;
  font-size: 14px;
  color: var(--mut);
}
.input-dummy.active {
  color: var(--tx);
}
.att {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: #98948b;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.06);
}
.send {
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 50%;
  background: var(--tx);
  color: #121212;
  display: grid;
  place-items: center;
  border: none;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0,0,0,0.25);
}
.send.idle {
  opacity: 0.28;
  cursor: default;
}
.send.active {
  opacity: 1;
  background: var(--tx);
}
.send.is-stop {
  background: var(--tx);
  color: #121212;
  opacity: 1;
}

/* Icons */
.ic {
  width: 15px;
  height: 15px;
  display: block;
}
</style>
</head>
<body>

<h2>Current Send vs Current Stop vs Proposed Refinements</h2>

<!-- 1. Send idle -->
<div class="row">
  <div class="label">Send (idle)</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy">Ask a question or steer...</div>
    <div class="send idle">
      <svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 19V5M6 11l6-6 6 6" />
      </svg>
    </div>
  </div>
</div>

<!-- 2. Send active (has text) -->
<div class="row">
  <div class="label">Send (active with text)</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy active">Add stairs to the entrance</div>
    <div class="send active">
      <svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 19V5M6 11l6-6 6 6" />
      </svg>
    </div>
  </div>
</div>

<!-- 3. Current Stop (Micro ~6.4px) -->
<div class="row">
  <div class="label">CURRENT Stop (Micro 6.4px)</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy">Generating 3D world...</div>
    <div class="send is-stop">
      <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor">
        <rect x="5" y="5" width="14" height="14" rx="2.5" />
      </svg>
    </div>
  </div>
</div>

<!-- 4. Proposed Option A: 10px Square (rx=2.5) -->
<div class="row">
  <div class="label">Option A (10px square, rx 2.5)</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy">Generating 3D world...</div>
    <div class="send is-stop">
      <svg width="10" height="10" viewBox="0 0 10 10" fill="currentColor">
        <rect width="10" height="10" rx="2.2" />
      </svg>
    </div>
  </div>
</div>

<!-- 5. Proposed Option B: 12px Square (rx=3) -->
<div class="row">
  <div class="label">Option B (12px square, rx 3) [Recommended]</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy">Generating 3D world...</div>
    <div class="send is-stop">
      <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
        <rect width="12" height="12" rx="2.8" />
      </svg>
    </div>
  </div>
</div>

<!-- 6. Proposed Option C: 14px Square (rx=3.5) -->
<div class="row">
  <div class="label">Option C (14px square, rx 3.5)</div>
  <div class="bar">
    <div class="att"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M12 5v14M5 12h14"/></svg></div>
    <div class="input-dummy">Generating 3D world...</div>
    <div class="send is-stop">
      <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor">
        <rect width="14" height="14" rx="3.2" />
      </svg>
    </div>
  </div>
</div>

<!-- 7. Close-up Comparison -->
<div style="margin-top: 30px;">
  <h3>Direct Side-by-Side Button Comparison (36px circles)</h3>
  <div style="display: flex; gap: 20px; align-items: center; background: #171615; padding: 24px; border-radius: 16px; border: 1px solid #262523;">
    <div style="text-align: center;">
      <div class="send active" style="margin: 0 auto 8px;">
        <svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 19V5M6 11l6-6 6 6" />
        </svg>
      </div>
      <span style="font-size: 11px; color: var(--soft);">Send Arrow</span>
    </div>
    
    <div style="text-align: center;">
      <div class="send is-stop" style="margin: 0 auto 8px;">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor">
          <rect x="5" y="5" width="14" height="14" rx="2.5" />
        </svg>
      </div>
      <span style="font-size: 11px; color: #ef4444;">Current (6.4px)</span>
    </div>

    <div style="text-align: center;">
      <div class="send is-stop" style="margin: 0 auto 8px;">
        <svg width="10" height="10" viewBox="0 0 10 10" fill="currentColor">
          <rect width="10" height="10" rx="2.2" />
        </svg>
      </div>
      <span style="font-size: 11px; color: var(--soft);">10px</span>
    </div>

    <div style="text-align: center;">
      <div class="send is-stop" style="margin: 0 auto 8px; box-shadow: 0 0 0 2px #4ade80;">
        <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
          <rect width="12" height="12" rx="2.8" />
        </svg>
      </div>
      <span style="font-size: 11px; color: #4ade80; font-weight: 600;">12px (Best match)</span>
    </div>

    <div style="text-align: center;">
      <div class="send is-stop" style="margin: 0 auto 8px;">
        <svg width="13" height="13" viewBox="0 0 13 13" fill="currentColor">
          <rect width="13" height="13" rx="3.0" />
        </svg>
      </div>
      <span style="font-size: 11px; color: var(--soft);">13px</span>
    </div>

    <div style="text-align: center;">
      <div class="send is-stop" style="margin: 0 auto 8px;">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor">
          <rect width="14" height="14" rx="3.2" />
        </svg>
      </div>
      <span style="font-size: 11px; color: var(--soft);">14px</span>
    </div>
  </div>
</div>

</body>
</html>
"""

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 900, "height": 850})
        await page.set_content(HTML)
        out_path = r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\stop_button_size_comparison.png"
        await page.screenshot(path=out_path)
        print("Screenshot saved to", out_path)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())

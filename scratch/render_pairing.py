import asyncio
from playwright.async_api import async_playwright

HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
:root {
  --bg: #121211;
  --tx: #eceae6;
  --soft: #98948b;
  --mut: #686560;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
body {
  background: #0f0f0e;
  color: var(--tx);
  font-family: var(--sans);
  padding: 40px;
}
.test-grid {
  display: flex;
  flex-direction: column;
  gap: 32px;
  max-width: 800px;
}
.pair-row {
  background: #171615;
  border: 1px solid #262523;
  border-radius: 18px;
  padding: 20px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.desc {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.title {
  font-size: 15px;
  font-weight: 500;
  color: #fff;
}
.sub {
  font-size: 12px;
  color: var(--soft);
}
.buttons-group {
  display: flex;
  align-items: center;
  gap: 16px;
}
.btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--tx);
  color: #121212;
  display: grid;
  place-items: center;
  border: none;
  box-shadow: 0 2px 8px rgba(0,0,0,0.3);
}
.btn.idle {
  background: rgba(255,255,255,0.08);
  color: rgba(255,255,255,0.3);
  box-shadow: none;
}
.btn-label {
  font-size: 11px;
  color: var(--soft);
  text-align: center;
  margin-top: 6px;
}
.btn-col {
  display: flex;
  flex-direction: column;
  align-items: center;
}

/* Zoomed preview */
.zoom-container {
  margin-top: 40px;
  padding: 24px;
  background: #171615;
  border: 1px solid #262523;
  border-radius: 18px;
}
.zoom-flex {
  display: flex;
  gap: 40px;
  align-items: center;
  margin-top: 16px;
}
.zoom-box {
  transform: scale(2.5);
  transform-origin: top left;
  margin-right: 80px;
  margin-bottom: 60px;
}
</style>
</head>
<body>

<h2 style="margin-bottom: 24px;">Optical Pairing: Send Arrow vs Stop Icon</h2>

<div class="test-grid">

  <!-- Set 1: Baseline current send vs 11px stop -->
  <div class="pair-row">
    <div class="desc">
      <div class="title">Pair 1: Standard Arrow + 11px Stop (rx=2.4)</div>
      <div class="sub">Stop is ~30% of button diameter, subtle rounded corners</div>
    </div>
    <div class="buttons-group">
      <div class="btn-col">
        <div class="btn idle">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn-label">Idle</div>
      </div>
      <div class="btn-col">
        <div class="btn">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn-label">Send</div>
      </div>
      <div class="btn-col">
        <div class="btn">
          <svg width="11" height="11" viewBox="0 0 11 11" fill="currentColor">
            <rect width="11" height="11" rx="2.4" />
          </svg>
        </div>
        <div class="btn-label">Stop (11px)</div>
      </div>
    </div>
  </div>

  <!-- Set 2: Standard Arrow + 12px Stop -->
  <div class="pair-row" style="border-color: #3b82f6;">
    <div class="desc">
      <div class="title" style="color: #60a5fa;">Pair 2: Standard Arrow + 12px Stop (rx=2.6) [Optimal Optical Match]</div>
      <div class="sub">Stop is 33% (1/3) of button diameter; matches visual volume of 16px arrow</div>
    </div>
    <div class="buttons-group">
      <div class="btn-col">
        <div class="btn idle">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn-label">Idle</div>
      </div>
      <div class="btn-col">
        <div class="btn">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn-label">Send</div>
      </div>
      <div class="btn-col">
        <div class="btn" style="box-shadow: 0 0 0 2px #3b82f6;">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <rect width="12" height="12" rx="2.6" />
          </svg>
        </div>
        <div class="btn-label" style="color: #60a5fa; font-weight: 600;">Stop (12px)</div>
      </div>
    </div>
  </div>

  <!-- Set 3: Standard Arrow + 13px Stop -->
  <div class="pair-row">
    <div class="desc">
      <div class="title">Pair 3: Standard Arrow + 13px Stop (rx=2.8)</div>
      <div class="sub">Stop is 36% of button diameter, slightly heavier mass</div>
    </div>
    <div class="buttons-group">
      <div class="btn-col">
        <div class="btn">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn-label">Send</div>
      </div>
      <div class="btn-col">
        <div class="btn">
          <svg width="13" height="13" viewBox="0 0 13 13" fill="currentColor">
            <rect width="13" height="13" rx="2.8" />
          </svg>
        </div>
        <div class="btn-label">Stop (13px)</div>
      </div>
    </div>
  </div>

  <!-- Set 4: Old vs New side by side -->
  <div class="pair-row">
    <div class="desc">
      <div class="title">Direct Contrast: Old Micro (6.4px) vs New (12px)</div>
      <div class="sub">Showing exact scale difference against same 36px circle</div>
    </div>
    <div class="buttons-group">
      <div class="btn-col">
        <div class="btn" style="border: 1px dashed #ef4444;">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor">
            <rect x="5" y="5" width="14" height="14" rx="2.5" />
          </svg>
        </div>
        <div class="btn-label" style="color: #ef4444;">Old Micro (6.4px)</div>
      </div>
      <div class="btn-col">
        <div class="btn" style="border: 1px solid #10b981;">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <rect width="12" height="12" rx="2.6" />
          </svg>
        </div>
        <div class="btn-label" style="color: #10b981;">New (12px)</div>
      </div>
    </div>
  </div>

</div>

<!-- 2.5x Zoom Section -->
<div class="zoom-container">
  <div class="title" style="margin-bottom: 24px;">2.5x Zoom Preview (Send vs Stop in Pair 2)</div>
  <div class="zoom-flex">
    <div class="zoom-box">
      <div style="display: flex; gap: 14px;">
        <div class="btn">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="19" x2="12" y2="5" />
            <polyline points="5 12 12 5 19 12" />
          </svg>
        </div>
        <div class="btn">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor">
            <rect width="12" height="12" rx="2.6" />
          </svg>
        </div>
      </div>
    </div>
  </div>
</div>

</body>
</html>
"""

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 900, "height": 920})
        await page.set_content(HTML)
        out_path = r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\optical_pairing_send_stop.png"
        await page.screenshot(path=out_path)
        print("Screenshot saved to", out_path)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())

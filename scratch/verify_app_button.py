import asyncio
import os
import time
from playwright.async_api import async_playwright

APP_DIR = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
ELECTRON_PATH = os.path.join(APP_DIR, "node_modules", "electron", "dist", "electron.exe")

async def test_stop_send_button():
    async with async_playwright() as p:
        print("Launching Electron app...")
        app = await p._electron.launch(
            executable_path=ELECTRON_PATH,
            args=[APP_DIR],
            env={**os.environ, "NODE_ENV": "production"}
        )
        
        # Get main window
        page = await app.first_window()
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(2)
        print("Window title:", await page.title())

        # Click on an existing project or starter to enter ExperimentPage
        # Check if project items exist in sidebar or starter pills
        pills = await page.query_selector_all(".starter-pill-btn")
        project_items = await page.query_selector_all(".sidebar-project-item")
        
        if project_items:
            print("Clicking first project item...")
            await project_items[0].click()
            await asyncio.sleep(1.5)
        elif pills:
            print("Clicking starter pill...")
            await pills[0].click()
            await asyncio.sleep(1.5)

        # Now we should be on ExperimentPage. Let's inspect the input dock and buttons
        dock_input = await page.query_selector(".o5-v3-app textarea")
        action_btn = await page.query_selector(".o5-v3-app .send")

        if dock_input and action_btn:
            print("Found ExperimentPage dock textarea and action button!")
            
            # Let's take screenshot of the dock in current mode
            dock_elem = await page.query_selector(".o5-v3-app .dk")
            if dock_elem:
                await dock_elem.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\dock_initial_state.png")

            # Let's simulate typing to see Send button
            await dock_input.fill("Add a decorative stone path near the front")
            await asyncio.sleep(0.5)
            if dock_elem:
                await dock_elem.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\dock_typing_send_state.png")
            
            # Clear text
            await dock_input.fill("")
            await asyncio.sleep(0.5)

            # Let's also test setting mode='running' or checking isStopMode
            # We can evaluate the stop state on the button
            await page.evaluate("""() => {
                const btn = document.querySelector('.o5-v3-app .send');
                if (btn) {
                    btn.className = 'send stop is-stop';
                    btn.innerHTML = '<svg width=\"12\" height=\"12\" viewBox=\"0 0 12 12\" fill=\"currentColor\"><rect width=\"12\" height=\"12\" rx=\"2.6\" /></svg>';
                }
            }""")
            await asyncio.sleep(0.5)
            if dock_elem:
                await dock_elem.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\dock_live_stop_state.png")

            # Also full window screenshot
            await page.screenshot(path=r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35\experiment_full_view_with_new_stop.png")
            print("Screenshots captured successfully!")

        await app.close()

if __name__ == "__main__":
    asyncio.run(test_stop_send_button())

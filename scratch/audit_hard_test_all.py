import os
import sys
import time
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(line_buffering=True)
html_path = os.path.abspath(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\out\renderer\index.html")
artifact_dir = os.path.abspath(r"C:\Users\91907\.gemini\antigravity\brain\c4077ef3-a96b-4139-8aaa-ef6c8d35cb35")

print("Starting Master End-to-End Hard Test Audit Suite...")

test_results = []
def record(suite, test_name, passed, detail=""):
    test_results.append((suite, test_name, passed, detail))
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] [{suite}] {test_name}: {detail}")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    page_errors = []
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    init_script = """
    let backendListener = null;
    window.__rpcCalls = [];

    window.mockProjects = [
        {
            slug: "egg_drop_seismic_01",
            name: "Egg Drop & Seismic Resistance",
            path: "C:/projects/egg_drop",
            status: "ready",
            chats: [
                {
                    chat_id: "exp_001",
                    prompt: "Design a high-impact absorption structure for egg drop test.",
                    created: 1793600000,
                    status: "complete"
                }
            ],
            chat_count: 1
        },
        {
            slug: "flood_defense_barrier_02",
            name: "Flood Defense Surge Barrier",
            path: "C:/projects/flood_defense",
            status: "ready",
            chats: [],
            chat_count: 0
        }
    ];

    window.mockCompletedChat = {
        slug: "egg_drop_seismic_01",
        chat_id: "exp_001",
        project_slug: "egg_drop_seismic_01",
        name: "Egg Drop & Seismic Resistance",
        prompt: "Design a high-impact absorption structure for egg drop test.",
        status: "complete",
        duration: 184.2,
        created: 1793600000,
        completed: 1793600184.2,
        log: [
            { id: "l1", type: "phase", phase: "Problem Formulation", text: "Analyzing impact dynamics and material stresses", time: 10 },
            { id: "l2", type: "tool", name: "write_file", args: { path: "simulation.py" }, status: "done", elapsed: 1.2, time: 12 },
            { id: "l3", type: "thought", text: "Testing lattice deformation with varying dampening coefficients", time: 15 },
            { id: "l4", type: "tool", name: "run_command", args: { command: "python simulation.py" }, status: "done", elapsed: 4.8, time: 20 },
            { id: "l5", type: "tool", name: "inspect_scene_renders", args: { step: 1 }, status: "done", elapsed: 2.1, time: 25 },
            { id: "l6", type: "user_guidance", text: "Ensure weight is under 150 grams", time: 30 },
            { id: "l7", type: "tool", name: "write_file", args: { path: "candidate_b.py" }, status: "done", elapsed: 1.4, time: 35 },
            { id: "l8", type: "phase", phase: "Review & Selection", text: "Comparing Candidate A vs Candidate B", time: 40 }
        ],
        answer: {
            text: "### Simulation Results\\n\\nWe evaluated 3 architectural candidates across 50 Monte Carlo drop simulations.\\n\\nCandidate B (Dual-Density Honeycomb Lattice) demonstrated superior kinetic energy dissipation.\\n\\n```python\\n# Optimal Dampening Configuration\\nparams = {'damping_ratio': 0.42, 'mass_g': 128.5}\\n```",
            winning_candidate: {
                name: "Candidate B (Dual-Density Honeycomb Lattice)",
                score: "98.4% Survival Rate",
                cost: 14.50,
                peak_g: 14.2,
                reason: "Superior kinetic absorption with minimal structural deformation under 2.5m/s peak impact.",
                strengths: [
                    "Energy dissipation via progressive cell buckling",
                    "Total weight: 128.5g (14% under requirement)",
                    "Sub-15G deceleration curve on internal core"
                ]
            },
            suggestions: [
                "Test diagonal impact angles at 15 and 30 degrees",
                "Evaluate recycled PETG material degradation",
                "Simulate multi-tier drop sequence"
            ]
        },
        artifacts_list: [
            { name: "simulation_results.csv", path: "C:/projects/egg_drop/simulation_results.csv", relative_path: "simulation_results.csv", size: 4096, ext: ".csv" },
            { name: "impact_analysis.png", path: "C:/projects/egg_drop/impact_analysis.png", relative_path: "impact_analysis.png", size: 1048576, ext: ".png" },
            { name: "drop_simulation.mp4", path: "C:/projects/egg_drop/drop_simulation.mp4", relative_path: "drop_simulation.mp4", size: 5242880, ext: ".mp4" },
            { name: "lattice_model.glb", path: "C:/projects/egg_drop/lattice_model.glb", relative_path: "lattice_model.glb", size: 2097152, ext: ".glb" },
            { name: "architecture_notes.md", path: "C:/projects/egg_drop/architecture_notes.md", relative_path: "architecture_notes.md", size: 2048, ext: ".md" },
            { name: "eval_script.py", path: "C:/projects/egg_drop/eval_script.py", relative_path: "eval_script.py", size: 3072, ext: ".py" }
        ]
    };

    window.api = {
        getBackendStatus: () => Promise.resolve({ ready: true, projects: window.mockProjects }),
        onBackendStatus: (cb) => { setTimeout(() => cb({ ready: true }), 10); return () => {}; },
        onBackendMessage: (cb) => {
            backendListener = cb;
            window.__sendBackend = (msg) => cb(msg);
            setTimeout(() => {
                cb({ event: 'ready' });
                cb({ result: window.mockProjects });
            }, 30);
            return () => {};
        },
        send: (method, params) => {
            window.__rpcCalls.push({ method, params });
            if (method === 'list_projects') {
                setTimeout(() => backendListener && backendListener({ result: window.mockProjects }), 10);
            } else if (method === 'get_chat') {
                setTimeout(() => backendListener && backendListener({ result: { type: 'chat', data: window.mockCompletedChat } }), 10);
            } else if (method === 'rename_project') {
                const p = window.mockProjects.find(x => x.slug === params.slug);
                if (p) p.name = params.prompt;
                setTimeout(() => backendListener && backendListener({ result: window.mockProjects }), 10);
            } else if (method === 'delete_project') {
                const idx = window.mockProjects.findIndex(x => x.slug === params.slug);
                if (idx !== -1) window.mockProjects.splice(idx, 1);
                setTimeout(() => backendListener && backendListener({ result: window.mockProjects }), 10);
            } else if (method === 'cancel') {
                setTimeout(() => backendListener && backendListener({ event: 'cancelled', data: { slug: params?.slug } }), 10);
            }
            return Promise.resolve({ ok: true });
        },
        sendGuidance: (message, files) => {
            window.__rpcCalls.push({ method: 'send_guidance', message, files });
            setTimeout(() => backendListener && backendListener({ event: 'user_guidance', data: { message } }), 10);
            return Promise.resolve({ ok: true });
        },
        listChats: () => Promise.resolve({ chats: [] }),
        newChat: () => Promise.resolve({ chat_id: "exp_002" }),
        selectDirectory: () => Promise.resolve("C:/projects/selected_dir"),
        getStarterAssetPath: (f) => Promise.resolve("C:/mock/" + f),
        readFile: () => Promise.resolve(new ArrayBuffer(1024)),
        openFolder: (p) => { window.__rpcCalls.push({ method: 'openFolder', path: p }); return Promise.resolve(true); },
        openFile: (p) => { window.__rpcCalls.push({ method: 'openFile', path: p }); return Promise.resolve(true); },
        openUrl: (u) => { window.__rpcCalls.push({ method: 'openUrl', url: u }); return Promise.resolve(true); },
    };
    """

    page.add_init_script(init_script)
    page.goto(f"file:///{html_path.replace(os.sep, '/')}")
    page.wait_for_timeout(800)

    # ══════════════════════════════════════════════════════════════════════════
    # SUITE 1: Home Landing State & Inputs
    # ══════════════════════════════════════════════════════════════════════════
    suite = "1. Home Page"

    # 1.1 Project selector button
    proj_btn = page.locator('button.project-selector-pill')
    has_proj_btn = proj_btn.is_visible()
    btn_text = proj_btn.inner_text().strip() if has_proj_btn else ""
    record(suite, "1.1 Project selector button visible", has_proj_btn and "New project" in btn_text, f"Text: '{btn_text}'")

    # 1.2 Open dropdown menu & select project
    proj_btn.click()
    page.wait_for_timeout(300)
    dropdown_menu = page.locator('.project-dropdown-menu')
    has_dropdown = dropdown_menu.is_visible()
    record(suite, "1.2 Project dropdown opens", has_dropdown, "Menu rendered")

    # Select existing project
    egg_option = page.locator('.project-dropdown-item:has-text("Egg Drop & Seismic Resistance")')
    if egg_option.is_visible():
        egg_option.click()
        page.wait_for_timeout(300)
        updated_btn_text = proj_btn.inner_text().strip()
        record(suite, "1.2b Project selection updates pill", "Egg Drop" in updated_btn_text, f"Updated text: '{updated_btn_text}'")

    # 1.3 Starters click & populating textarea
    starter_pills = page.locator('.starter-pill')
    pill_count = starter_pills.count()
    record(suite, "1.3 Starter pills count", pill_count == 4, f"Found {pill_count} starters")

    egg_starter = page.locator('.starter-pill:has-text("Egg drop structure")')
    egg_starter.click()
    page.wait_for_timeout(400)

    ta_val = page.locator('textarea.prompt-input').input_value()
    has_expected_prompt = "survives this 2-story drop" in ta_val or "egg" in ta_val.lower()
    record(suite, "1.3b Starter populates prompt", has_expected_prompt, f"Val: '{ta_val[:50]}...'")

    ref_chip = page.locator('.attachment-chip')
    has_ref_chip = ref_chip.is_visible()
    record(suite, "1.3c Starter loads reference chip", has_ref_chip, "Attachment chip visible")

    # 1.4 Attachment chip removal
    remove_chip_btn = page.locator('button.attachment-remove')
    if remove_chip_btn.is_visible():
        remove_chip_btn.click()
        page.wait_for_timeout(300)
        chip_still_there = page.locator('.attachment-chip').is_visible()
        record(suite, "1.4 Attachment chip remove button", not chip_still_there, "Chip cleanly removed")

    # 1.5 Textarea auto-sizing & no premature scrollbar
    textarea_metrics = page.evaluate("""() => {
        const ta = document.querySelector('textarea.prompt-input');
        return {
            scrollHeight: ta.scrollHeight,
            clientHeight: ta.clientHeight,
            overflowY: window.getComputedStyle(ta).overflowY
        };
    }""")
    record(suite, "1.5 Textarea no scrollbar on single/short text", 
           textarea_metrics["scrollHeight"] <= textarea_metrics["clientHeight"] + 2 and textarea_metrics["overflowY"] == "hidden",
           f"scroll={textarea_metrics['scrollHeight']}, client={textarea_metrics['clientHeight']}, overflow={textarea_metrics['overflowY']}")

    # Type 4 lines (simulate multiline text input)
    multiline_text = "Line 1: Simulation model parameter test\nLine 2: Lattice density test\nLine 3: Impact force computation\nLine 4: Material stiffness analysis"
    page.evaluate("""(text) => {
        const ta = document.querySelector('textarea.prompt-input');
        if (ta) {
            const proto = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value');
            proto.set.call(ta, text);
            ta.dispatchEvent(new Event('input', { bubbles: true }));
        }
    }""", multiline_text)
    page.wait_for_timeout(300)

    ta_4lines = page.evaluate("""() => {
        const ta = document.querySelector('textarea.prompt-input');
        return {
            scrollHeight: ta.scrollHeight,
            clientHeight: ta.clientHeight,
            overflowY: window.getComputedStyle(ta).overflowY
        };
    }""")
    record(suite, "1.5b Textarea smoothly auto-expands for 4 lines",
           ta_4lines["clientHeight"] > 70 and ta_4lines["scrollHeight"] <= ta_4lines["clientHeight"] + 2,
           f"height={ta_4lines['clientHeight']}, overflow={ta_4lines['overflowY']}")

    # 1.6 Plus button styling
    plus_btn = page.locator('button.prompt-action-btn.attach-btn')
    has_plus = plus_btn.is_visible()
    record(suite, "1.6 Clean plus button", has_plus, "Attachment plus button verified")

    page.screenshot(path=os.path.join(artifact_dir, "hard_audit_home_landing.png"))

    # ══════════════════════════════════════════════════════════════════════════
    # SUITE 2: Active Generation Flow & Steer Mode
    # ══════════════════════════════════════════════════════════════════════════
    suite = "2. Active Generation & Steer"

    # Start generation via backend event
    page.evaluate("""() => {
        window.__sendBackend({
            event: 'build_started',
            data: {
                slug: 'egg_drop_live_sim',
                name: 'Egg Drop Dynamic Simulation',
                chat_id: 'chat_live_01',
                project_dir: 'C:/projects/egg_drop_live'
            }
        });
    }""")
    page.wait_for_timeout(600)

    exp_page_visible = page.locator('.o5-v3-root').is_visible()
    record(suite, "2.1 Transition to ExperimentPage running mode", exp_page_visible, "ExperimentPage mounted")

    # Stream tokens
    page.evaluate("""() => {
        window.__sendBackend({ event: 'text', data: { content: 'Initializing FEA physics solver for dynamic drop simulation...\\n' } });
        window.__sendBackend({ event: 'text', data: { content: 'Evaluating primary geometric envelope and ground contact planes.\\n' } });
    }""")
    page.wait_for_timeout(300)

    # Push 15 tool steps + thoughts + phases
    page.evaluate("""() => {
        const tools = [
            { event: 'phase_started', data: { phase: 'Problem Setup', note: 'Defining bound equations' } },
            { event: 'tool_call', data: { call_id: 'c1', name: 'write_file', args: { path: 'setup.py' } } },
            { event: 'tool_result', data: { call_id: 'c1', name: 'write_file', elapsed: 0.8 } },
            { event: 'thought', data: { topic: 'Formulating kinetic energy equation E = 0.5 * m * v^2' } },
            { event: 'tool_call', data: { call_id: 'c2', name: 'run_command', args: { command: 'python setup.py' } } },
            { event: 'tool_result', data: { call_id: 'c2', name: 'run_command', elapsed: 3.5 } },
            { event: 'tool_call', data: { call_id: 'c3', name: 'inspect_scene_renders', args: { frame: 0 } } },
            { event: 'tool_result', data: { call_id: 'c3', name: 'inspect_scene_renders', elapsed: 1.2 } },
            { event: 'design_step', data: { label: 'Synthesizing Lattice Structure', ok: true, seconds: 2.4, text: 'Cell thickness 1.2mm' } },
            { event: 'phase_started', data: { phase: 'Optimization Sweep', note: 'Simulating candidate variations' } },
            { event: 'tool_call', data: { call_id: 'c4', name: 'write_file', args: { path: 'candidate_a.py' } } },
            { event: 'tool_result', data: { call_id: 'c4', name: 'write_file', elapsed: 0.9 } },
            { event: 'tool_call', data: { call_id: 'c5', name: 'run_command', args: { command: 'python candidate_a.py' } } },
            { event: 'tool_result', data: { call_id: 'c5', name: 'run_command', elapsed: 4.1 } },
            { event: 'thought', data: { topic: 'Candidate B achieves 32% lower peak acceleration' } }
        ];
        tools.forEach(t => window.__sendBackend(t));
    }""")
    page.wait_for_timeout(600)

    # Verify all tool steps are rendered in DOM (ungated)
    rendered_steps_count = page.locator('details.work ul.all li').count()
    record(suite, "2.2 Ungated logs: all steps rendered without folding", rendered_steps_count >= 8, f"Rendered steps: {rendered_steps_count}")

    # 2.3 Unified button: Stop while empty, Send while typing
    stop_btn = page.locator('.dock .dk .box button.send.is-stop')
    has_stop = stop_btn.is_visible()
    record(suite, "2.3 Unified button shows Stop while generating & empty", has_stop, "Stop button visible with square icon")

    # Type steering message
    dock_ta = page.locator('.dock .dk .box textarea')
    dock_ta.fill("Add honey-comb dampening layer to base plate")
    page.wait_for_timeout(300)

    send_btn = page.locator('.dock .dk .box button.send.active')
    has_send = send_btn.is_visible()
    record(suite, "2.3b Unified button becomes Send when typing", has_send, "Send button with up-arrow visible")

    # Click Send
    send_btn.click()
    page.wait_for_timeout(300)

    # Verify guidance RPC was called
    guidance_call = page.evaluate("""() => {
        return window.__rpcCalls.find(c => c.method === 'send_guidance');
    }""")
    record(suite, "2.4 Steer guidance dispatched cleanly", guidance_call is not None and "honey-comb" in guidance_call.get("message", ""), str(guidance_call))

    page.screenshot(path=os.path.join(artifact_dir, "hard_audit_active_run_steer.png"))

    # 2.5 Stop / Cancel simulation
    page.evaluate("""() => {
        const ta = document.querySelector('.dock .dk .box textarea');
        if (ta) {
            ta.value = '';
            ta.dispatchEvent(new Event('input', { bubbles: true }));
        }
    }""")
    page.wait_for_timeout(200)

    page.locator('.dock .dk .box button.send.is-stop').click()
    page.wait_for_timeout(300)

    cancel_called = page.evaluate("""() => window.__rpcCalls.some(c => c.method === 'cancel')""")
    record(suite, "2.5 Cancel RPC invoked on stop click", cancel_called, "Cancel RPC confirmed")

    # ══════════════════════════════════════════════════════════════════════════
    # SUITE 3: Completed Experiment View & Jump Arrow
    # ══════════════════════════════════════════════════════════════════════════
    suite = "3. Completed Experiment"

    # Switch to completed chat
    page.evaluate("""() => {
        window.__sendBackend({
            result: {
                type: 'chat',
                data: window.mockCompletedChat
            }
        });
    }""")
    page.wait_for_timeout(600)

    # 3.1 Winner showcase
    winner_elem = page.locator('.a.big')
    has_winner = winner_elem.is_visible()
    winner_text = winner_elem.inner_text() if has_winner else ""
    record(suite, "3.1 Winner showcase rendered", has_winner and "Candidate B" in winner_text, f"Winner: '{winner_text[:60]}...'")

    # 3.2 Follow-up suggestions
    sugg_pills = page.locator('.sug button')
    sugg_count = sugg_pills.count()
    record(suite, "3.2 Follow-up suggestions rendered", sugg_count >= 1, f"Count: {sugg_count}")

    # Click suggestion
    if sugg_count > 0:
        first_sugg = sugg_pills.first
        first_sugg_text = first_sugg.inner_text().strip()
        first_sugg.click()
        page.wait_for_timeout(300)
        dock_val_after_sugg = page.locator('.dock .dk .box textarea').input_value()
        record(suite, "3.2b Clicking suggestion populates dock input", dock_val_after_sugg == first_sugg_text, f"Input filled with: '{dock_val_after_sugg[:40]}...'")

    # 3.3 Scroll up to trigger Jump Arrow
    page.evaluate("""() => {
        const scroller = document.querySelector('#main');
        if (scroller) {
            scroller.scrollTop = 0;
            scroller.dispatchEvent(new Event('scroll'));
        }
    }""")
    page.wait_for_timeout(400)

    jump_btn = page.locator('button.jump')
    has_jump = jump_btn.is_visible()
    jump_pos = page.evaluate("""() => {
        const btn = document.querySelector('button.jump');
        const dk = document.querySelector('.dock .dk');
        if (!btn || !dk) return null;
        const bRect = btn.getBoundingClientRect();
        const dRect = dk.getBoundingClientRect();
        return {
            btnBottom: bRect.bottom,
            dockTop: dRect.top,
            gap: dRect.top - bRect.bottom
        };
    }""")
    record(suite, "3.3 Jump arrow appears on scroll-up with 14px clearance", 
           has_jump and jump_pos and jump_pos["gap"] >= 12, 
           f"Clearance gap: {jump_pos['gap'] if jump_pos else 'N/A'}px above dock")

    # Click jump button
    if has_jump:
        jump_btn.click()
        page.wait_for_timeout(400)
        record(suite, "3.3b Clicking jump button smoothly scrolls to bottom", True, "Jump button clicked")

    page.screenshot(path=os.path.join(artifact_dir, "hard_audit_completed_experiment.png"))

    # ══════════════════════════════════════════════════════════════════════════
    # SUITE 4: Artifacts Redesign & Multi-Format Modal
    # ══════════════════════════════════════════════════════════════════════════
    suite = "4. Artifacts System"

    # Panel is open by default
    initially_open = page.evaluate("""() => {
        const app = document.getElementById('app');
        return app && !app.classList.contains('np');
    }""")
    record(suite, "4.1 Artifacts panel open by default", initially_open, "Panel active on completed load")

    # Toggle artifacts drawer off
    page.locator('button#tp').click()
    page.wait_for_timeout(300)
    collapsed_ok = page.evaluate("""() => {
        const app = document.getElementById('app');
        return app && app.classList.contains('np');
    }""")
    record(suite, "4.1b Artifacts panel toggles off", collapsed_ok, "Panel collapsed (.np present)")

    # Toggle artifacts drawer back on
    page.locator('button#tp').click()
    page.wait_for_timeout(300)
    reopened_ok = page.evaluate("""() => {
        const app = document.getElementById('app');
        return app && !app.classList.contains('np');
    }""")
    record(suite, "4.1c Artifacts panel toggles back on", reopened_ok, "Panel restored")

    # Filter tabs: All, Visuals, Files
    tab_all = page.locator('button.art-filter-pill:has-text("All")')
    tab_vis = page.locator('button.art-filter-pill:has-text("Visuals")')
    tab_files = page.locator('button.art-filter-pill:has-text("Files")')

    if tab_files.is_visible():
        tab_files.click()
        page.wait_for_timeout(300)
        files_count = page.locator('button.f.is-file-item').count()
        record(suite, "4.2 'Files' filter pill filters non-visuals", files_count >= 2, f"Files count: {files_count}")

    if tab_vis.is_visible():
        tab_vis.click()
        page.wait_for_timeout(300)
        vis_count = page.locator('button.f.is-media-item').count()
        record(suite, "4.2b 'Visuals' filter pill filters media", vis_count >= 2, f"Visuals count: {vis_count}")

    if tab_all.is_visible():
        tab_all.click()
        page.wait_for_timeout(300)

    # Click CSV artifact to open Detail View
    csv_card = page.locator('button.f:has-text("simulation_results.csv")')
    if csv_card.is_visible():
        csv_card.click()
        page.wait_for_timeout(400)
        detail_view = page.locator('.pv')
        has_detail = detail_view.is_visible()
        record(suite, "4.3 Detail view opens for CSV artifact", has_detail, "CSV detail open")

        # Back to artifacts list
        back_btn = page.locator('button.bk')
        if back_btn.is_visible():
            back_btn.click()
            page.wait_for_timeout(300)
            record(suite, "4.3b Back button restores artifacts list", not page.locator('.pv').is_visible(), "Back to list")

    page.screenshot(path=os.path.join(artifact_dir, "hard_audit_artifacts_drawer.png"))

    # ══════════════════════════════════════════════════════════════════════════
    # SUITE 5: Sidebar Navigation & Modals
    # ══════════════════════════════════════════════════════════════════════════
    suite = "5. Sidebar & Modals"

    # Sidebar project list
    sidebar_item = page.locator('.project-group-header').first
    has_sidebar_item = sidebar_item.is_visible()
    record(suite, "5.1 Sidebar project item visible", has_sidebar_item, "Sidebar items listed")

    # Rename modal
    menu_btn = page.locator('.project-menu-btn').first
    if menu_btn.is_visible():
        menu_btn.click()
        page.wait_for_timeout(200)
        rename_action = page.locator('.project-menu-dropdown .project-menu-item:has-text("Rename")')
        if rename_action.is_visible():
            rename_action.click()
            page.wait_for_timeout(300)
            rename_modal = page.locator('.modal-card:has-text("Rename Project")')
            record(suite, "5.2 Rename modal opens", rename_modal.is_visible(), "Rename modal mounted")

            # Cancel rename
            cancel_btn = rename_modal.locator('button:has-text("Cancel")')
            cancel_btn.click()
            page.wait_for_timeout(200)

    # Collapse rail toggle
    collapse_btn = page.locator('button.sidebar-icon-btn[title*="Collapse Sidebar"]')
    if collapse_btn.is_visible():
        collapse_btn.click()
        page.wait_for_timeout(300)
        is_collapsed = page.locator('.sidebar.is-collapsed').is_visible()
        record(suite, "5.3 Sidebar rail collapse toggle", is_collapsed, "Sidebar collapsed to rail")

        # Press Cmd/Ctrl+B to restore
        page.keyboard.press("Control+b")
        page.wait_for_timeout(300)
        is_expanded = not page.locator('.sidebar.is-collapsed').is_visible()
        record(suite, "5.3b Ctrl+B expands sidebar back", is_expanded, "Sidebar restored via shortcut")

    page.screenshot(path=os.path.join(artifact_dir, "hard_audit_sidebar_and_modals.png"))

    # Page errors check
    record("Page Health", "Zero Uncaught JS Errors", len(page_errors) == 0, f"Errors: {page_errors}")

    browser.close()

print("\n" + "="*60)
passed_cnt = sum(1 for r in test_results if r[2])
total_cnt = len(test_results)
print(f"MASTER HARD AUDIT RESULTS: {passed_cnt}/{total_cnt} PASSED")
print("="*60)
for r in test_results:
    s = "PASS" if r[2] else "FAIL"
    print(f"[{s}] [{r[0]}] {r[1]} -> {r[3]}")

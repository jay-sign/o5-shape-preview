from pathlib import Path

world_path = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\world.py")
content = world_path.read_text(encoding="utf-8")

old_block = """    def __init__(self, project_dir: str | Path, blend: str | Path | None = None, reporter=None):
        self.project = Project(project_dir)
                tool_scope.set_context(project=self.project, world=self)
        self.reporter = reporter
        self._cancelled = False
        self._pending_question = None
        self._answer_event = threading.Event()
        self._user_answer = None

        self.agent = Agent(
            model="gemini-3.8-flash-high",
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account="neuronode.data@gmail.com"
        )

        if blend:
            self.from_blend(Path(blend).resolve())
        elif (self.project.dir / "scene.blend").exists() and not self.has_world:
            try:
                self.from_blend(self.project.dir / "scene.blend")
            except Exception as e:
                print(f"Notice: legacy scene.blend found but skipped auto-conversion: {e}")

        def inject_guidance(self, message: str, files: list[str] | None = None):
        \"\"\"Handle guidance or answers sent by the user from the UI.\"\"\"
        if self._pending_question and not self._answer_event.is_set():
            self._user_answer = message
            self._answer_event.set()

    def ask_user(self, prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
        \"\"\"Use this method to ask the user a design or preference question with interactive choices.
        Args:
            prompt: The concise question to ask the user.
            options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
            default: Optional fallback answer if user does not answer within the timeout.
        \"\"\"
        parsed_opts = _parse_options_from_prompt(prompt, options)
        q_id = f"q_{int(time.time() * 1000)}"
        q_data = {
            "id": q_id,
            "type": "ask",
            "question": prompt,
            "prompt": prompt,
            "options": parsed_opts,
            "default": default or (parsed_opts[0]["t"] if parsed_opts else "Proceed with optimal defaults"),
            "status": "waiting_input",
            "time": time.time(),
        }
        self._pending_question = q_data
        self._answer_event.clear()
        self._user_answer = None

        if self.reporter:
            if hasattr(self.reporter, "ask_question"):
                self.reporter.ask_question(q_data)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._add({'type': 'ask', **q_data})
                self.reporter._emit('ask_question', q_data)

        # Wait for user input from UI (or cancel/timeout)
        self._answer_event.wait(timeout=180)

        if self._cancelled:
            return "Cancelled by user."

        answer = self._user_answer if self._user_answer else q_data["default"]

        if self.reporter:
            if hasattr(self.reporter, "question_answered"):
                self.reporter.question_answered(q_id, answer)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._emit('question_answered', {'id': q_id, 'answer': answer})

        self._pending_question = None
        return answer

        def cancel(self):"""

new_block = """    def __init__(self, project_dir: str | Path, blend: str | Path | None = None, reporter=None):
        self.project = Project(project_dir)
        tool_scope.set_context(project=self.project, world=self)
        self.reporter = reporter
        self._cancelled = False
        self._pending_question = None
        self._answer_event = threading.Event()
        self._user_answer = None

        self.agent = Agent(
            model="gemini-3.8-flash-high",
            prompts_dir=_PACKAGE_DIR / "prompts",
            primary_account="neuronode.data@gmail.com"
        )

        if blend:
            self.from_blend(Path(blend).resolve())
        elif (self.project.dir / "scene.blend").exists() and not self.has_world:
            try:
                self.from_blend(self.project.dir / "scene.blend")
            except Exception as e:
                print(f"Notice: legacy scene.blend found but skipped auto-conversion: {e}")

    def inject_guidance(self, message: str, files: list[str] | None = None):
        \"\"\"Handle guidance or answers sent by the user from the UI.\"\"\"
        if self._pending_question and not self._answer_event.is_set():
            self._user_answer = message
            self._answer_event.set()

    def ask_user(self, prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
        \"\"\"Use this method to ask the user a design or preference question with interactive choices.
        Args:
            prompt: The concise question to ask the user.
            options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
            default: Optional fallback answer if user does not answer within the timeout.
        \"\"\"
        parsed_opts = _parse_options_from_prompt(prompt, options)
        q_id = f"q_{int(time.time() * 1000)}"
        q_data = {
            "id": q_id,
            "type": "ask",
            "question": prompt,
            "prompt": prompt,
            "options": parsed_opts,
            "default": default or (parsed_opts[0]["t"] if parsed_opts else "Proceed with optimal defaults"),
            "status": "waiting_input",
            "time": time.time(),
        }
        self._pending_question = q_data
        self._answer_event.clear()
        self._user_answer = None

        if self.reporter:
            if hasattr(self.reporter, "ask_question"):
                self.reporter.ask_question(q_data)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._add({'type': 'ask', **q_data})
                self.reporter._emit('ask_question', q_data)

        # Wait for user input from UI (or cancel/timeout)
        self._answer_event.wait(timeout=180)

        if self._cancelled:
            return "Cancelled by user."

        answer = self._user_answer if self._user_answer else q_data["default"]

        if self.reporter:
            if hasattr(self.reporter, "question_answered"):
                self.reporter.question_answered(q_id, answer)
            elif hasattr(self.reporter, "_emit"):
                self.reporter._emit('question_answered', {'id': q_id, 'answer': answer})

        self._pending_question = None
        return answer

    def cancel(self):"""

# Normalize newlines
content = content.replace("\r\n", "\n")
old_block = old_block.replace("\r\n", "\n")
new_block = new_block.replace("\r\n", "\n")

assert old_block in content, "old_block not found in content"
content = content.replace(old_block, new_block, 1)
world_path.write_text(content, encoding="utf-8")
print("Indentation fixed successfully!")

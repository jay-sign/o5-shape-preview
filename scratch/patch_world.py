import re
from pathlib import Path

world_path = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\world.py")
content = world_path.read_text(encoding="utf-8")

# 1. Add threading import and helper before ask_user
helper_code = '''import threading

def _parse_options_from_prompt(prompt: str, options: list | None = None) -> list[dict]:
    """Ensure options are a list of dicts with 't' (title) and 'd' (description)."""
    if options and isinstance(options, list):
        parsed = []
        for i, opt in enumerate(options):
            if isinstance(opt, dict):
                t = opt.get('t') or opt.get('title') or opt.get('text') or str(opt)
                d = opt.get('d') or opt.get('description') or ''
                tag = opt.get('tag') or ('default' if i == 0 else '')
                parsed.append({'t': t, 'd': d, 'tag': tag})
            elif isinstance(opt, str):
                parsed.append({'t': opt, 'd': '', 'tag': 'default' if i == 0 else ''})
        if parsed:
            return parsed

    lower = (prompt or '').lower()
    if ' or ' in lower:
        parts = [p.strip().rstrip('?.,') for p in prompt.split(' or ')]
        if len(parts) == 2 and len(parts[0].split()) <= 6 and len(parts[1].split()) <= 6:
            opt1 = parts[0].split()[-1].capitalize() if parts[0].split() else parts[0].capitalize()
            opt2 = parts[1].split()[0].capitalize() if parts[1].split() else parts[1].capitalize()
            return [
                {'t': opt1, 'd': 'Recommended test condition.', 'tag': 'default'},
                {'t': opt2, 'd': 'Alternative configuration.'}
            ]

    return [
        {'t': 'Proceed with default', 'd': 'Use optimal engineering parameters.', 'tag': 'default'},
        {'t': 'Explore alternatives', 'd': 'Test broader configuration range.'}
    ]

# Module-level tool fallback for agent registration
def ask_user(prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
    """Use this method to ask the user a design or preference question with interactive choices.
    Args:
        prompt: The concise question to ask the user.
        options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
        default: Optional fallback answer if user does not answer within the timeout.
    """
    ctx = tool_scope.get_context()
    world = ctx.get('world') if ctx else None
    if world and hasattr(world, 'ask_user'):
        return world.ask_user(prompt, options=options, default=default)
    print("Require user input")
    try:
        return input(prompt + ":")
    except (EOFError, OSError):
        return default or "Proceed with your best engineering judgment and optimal defaults."
'''

# Replace original ask_user
content = re.sub(
    r"# A user ask method.*?(?=class World:)",
    helper_code + "\n",
    content,
    flags=re.DOTALL
)

# 2. In World.__init__, set world in context and initialize pending_question
init_addition = '''        tool_scope.set_context(project=self.project, world=self)
        self.reporter = reporter
        self._cancelled = False
        self._pending_question = None
        self._answer_event = threading.Event()
        self._user_answer = None'''

content = re.sub(
    r"tool_scope\.set_context\(project=self\.project\)\s+self\.reporter = reporter\s+self\._cancelled = False",
    init_addition,
    content
)

# 3. Add inject_guidance and ask_user methods to World
world_methods = '''    def inject_guidance(self, message: str, files: list[str] | None = None):
        """Handle guidance or answers sent by the user from the UI."""
        if self._pending_question and not self._answer_event.is_set():
            self._user_answer = message
            self._answer_event.set()

    def ask_user(self, prompt: str, options: list[str] | list[dict] | None = None, default: str | None = None) -> str:
        """Use this method to ask the user a design or preference question with interactive choices.
        Args:
            prompt: The concise question to ask the user.
            options: Optional list of choices (e.g. ['Raw', 'Hard-boiled'] or [{'t': 'Raw', 'd': 'Liquid inside'}]).
            default: Optional fallback answer if user does not answer within the timeout.
        """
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

    def cancel(self):'''

content = re.sub(
    r"def cancel\(self\):",
    world_methods,
    content,
    count=1
)

# 4. In cancel(self), also unblock _answer_event
cancel_addition = '''    def cancel(self):
        """Cancel running agent loops and simulation subprocesses."""
        self._cancelled = True
        if hasattr(self, '_answer_event'):
            self._answer_event.set()'''

content = re.sub(
    r"def cancel\(self\):\s+\"\"\"Cancel running agent loops and simulation subprocesses\.\"\"\"\s+self\._cancelled = True",
    cancel_addition,
    content
)

# 5. In _run_designer and _run_experiment:
# ensure self.ask_user is added to tools
content = re.sub(
    r"designer\.tools\.add\(ask_user\)",
    "designer.tools.add(self.ask_user)",
    content
)

world_path.write_text(content, encoding="utf-8")
print("world.py successfully patched!")

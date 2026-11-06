from pathlib import Path

server_path = Path(r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py")
content = server_path.read_text(encoding="utf-8")
content = content.replace("\r\n", "\n")

target = """    def user_guidance(self, message: str):
        self._add({'type': 'user_guidance', 'text': message, 'time': time.time()})
        self._emit('user_guidance', {'message': message, 'time': time.time()})"""

replacement = """    def user_guidance(self, message: str):
        self._add({'type': 'user_guidance', 'text': message, 'time': time.time()})
        self._emit('user_guidance', {'message': message, 'time': time.time()})

    def ask_question(self, q_data: dict):
        log(f"Waiting for user input: {q_data.get('question') or q_data.get('prompt')}")
        entry = {
            'type': 'ask',
            'id': q_data.get('id'),
            'question': q_data.get('question') or q_data.get('prompt'),
            'prompt': q_data.get('prompt') or q_data.get('question'),
            'options': q_data.get('options') or [],
            'status': 'waiting_input',
            'time': q_data.get('time') or time.time(),
        }
        self._add(entry, call_id=q_data.get('id'))
        self._emit('ask_question', q_data)

    def question_answered(self, q_id: str, answer: str):
        log(f"User answered question {q_id}: {answer}")
        self._update(q_id, status='answered', answer=answer)
        self._emit('question_answered', {'id': q_id, 'answer': answer})"""

assert target in content, "target not found in server.py"
content = content.replace(target, replacement, 1)

# Also ensure cancel sets _answer_event if active
cancel_target = """        try:
            if hasattr(runner, 'cancel'):
                runner.cancel()"""

cancel_replacement = """        try:
            if hasattr(runner, '_answer_event'):
                runner._answer_event.set()
            if hasattr(runner, 'cancel'):
                runner.cancel()"""

assert cancel_target in content, "cancel_target not found in server.py"
content = content.replace(cancel_target, cancel_replacement, 1)

server_path.write_text(content, encoding="utf-8")
print("server.py patched successfully!")

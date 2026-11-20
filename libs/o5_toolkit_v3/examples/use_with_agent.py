"""Attach the toolkit to an ai.Agent. Everything the tools write stays inside ./workspace."""
from ai import Agent                              # your library
from o5_toolkit import build_toolkit

agent = Agent(client_type="CODEX", model="...")
for collection in build_toolkit("workspace", include=["design", "charts", "tables", "deck", "qa", "story"]):
    agent.tools.include(collection)

print(agent.tools.list())                         # check names, descriptions and required inputs before the first model call
print(agent.tools.get("build_results_deck"))
response = agent.ask("Build the results deck for the numbers in results.json, then check every number on the slides.", auto_execute=True)

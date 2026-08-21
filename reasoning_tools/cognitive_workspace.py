from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from ai import Agent, AgentCancelled


# ---------------------------------------------------------------------------
# Mode-specific reasoning lenses
# ---------------------------------------------------------------------------

MODE_LENSES: dict[str, str] = {
    "design": """\
MODE: DESIGN — MAXIMUM AMBITION

You are designing something that should be *better than what was asked for*.
The user described a starting point, not a ceiling. Your job is to elevate it.

Priorities:
- Visual composition — guide the eye, create depth, reward looking closer
- Material authenticity — surfaces should feel real: weathering, wear, age,
  micro-detail that says "this object has a history"
- Atmospheric storytelling — lighting, particles, environmental details that
  create a mood and imply a world beyond the frame
- Detail density — think of every small thing that would exist in reality:
  moss in cracks, dust on ledges, rust on bolts, light catching edges,
  imperfections that prove something is real
- Scale relationships — objects should feel correct relative to each other
  and to a human viewer
- Ambition — push toward the most impressive version that's actually buildable
  with the available tools

Never settle. Never make something generic. Every element should feel
intentional and earned.""",

    "technical": """\
MODE: TECHNICAL

Prioritize: correctness, edge-case coverage, performance under load,
maintainability, clean interfaces, minimal coupling, testability, and
graceful degradation. Good engineering is boring on purpose — no clever
tricks that only the author can debug.""",

    "creative": """\
MODE: CREATIVE

Prioritize: originality, surprise, emotional resonance, breaking conventions
that deserve breaking, and novel combinations of familiar elements. Good
creative work makes the familiar strange and the strange familiar.
Push boundaries but keep internal consistency.""",

    "strategic": """\
MODE: STRATEGIC

Prioritize: leverage, positioning, optionality, reversibility, second-order
effects, timing, resource efficiency, and what happens when the environment
changes. Good strategy maximizes future options.""",

    "normal": """\
MODE: GENERAL

Balance correctness, simplicity, robustness, and practical value.
No single dimension dominates. Aim for quality in every dimension.""",
}


# ---------------------------------------------------------------------------
# Mode-specific taste dimensions
# ---------------------------------------------------------------------------

TASTE_DIMENSIONS: dict[str, str] = {
    "design": """\
Evaluate as a creative director reviewing a portfolio piece. Be demanding.

1. COMPOSITION — Does the arrangement guide the eye? Is there a clear focal
   point with supporting elements that don't compete? Does negative space work?
2. SCALE & PROPORTION — Do elements feel physically correct? Would a person
   standing in this scene feel the sizes are right?
3. MATERIAL HARMONY — Do surfaces belong together? Is there a coherent palette?
   Do textures tell a consistent age/weather/use story?
4. DEPTH & LAYERING — Is there foreground, midground, background? Do elements
   overlap and occlude naturally? Is there atmospheric perspective?
5. DETAIL DENSITY — Are there enough small details to reward close inspection?
   Moss, dust, wear, scratches, organic debris, light effects?
6. MOOD COHERENCE — Does every element serve the intended atmosphere? Does the
   lighting match the story? Would removing any element improve the mood?
7. AMBITION — Is this the best version of this scene, or a safe default?
   Did the design push toward something memorable?
8. THE SCROLL TEST — Would someone stop scrolling to look at this? Would they
   zoom in? Would they save it?

Do NOT reward complexity for its own sake. Reward complexity only when it
serves the image. The best designs look effortless.""",

    "technical": """\
1. Correctness — does it actually solve the stated problem?
2. Edge cases — what inputs or conditions would break it?
3. Performance — will it scale to realistic workloads?
4. Maintainability — can someone else understand and modify this?
5. Interface clarity — are the boundaries between components clean?
6. Failure modes — what happens when things go wrong?
7. Testability — can correctness be verified?
8. Simplicity — is there a simpler way that works as well?""",

    "creative": """\
1. Originality — does this feel genuinely new?
2. Emotional resonance — does it make you feel something specific?
3. Internal consistency — does the world it creates follow its own rules?
4. Surprise — is there a moment of unexpected delight?
5. Craft — is the execution as good as the idea?
6. Memorability — would you remember this a week later?
7. Risk-taking — does it take worthwhile creative risks?
8. Does it say something that needed saying?""",
}


# ---------------------------------------------------------------------------
# Mode-specific explorer roles
# ---------------------------------------------------------------------------

_DEFAULT_EXPLORER_ROLES: list[str] = [
    """\
ROLE: EXPLORER
Generate multiple viable approaches and look for surprising connections.
Avoid premature convergence.""",

    """\
ROLE: FIRST-PRINCIPLES ANALYST
Reduce the problem to fundamental mechanisms and derive solutions from them.
Challenge unnecessary assumptions.""",

    """\
ROLE: PRACTICAL ENGINEER
Design solutions that can survive implementation, maintenance, scale and edge cases.""",
]

EXPLORER_ROLES: dict[str, list[str]] = {
    "design": [
        """\
ROLE: DETAIL MAXIMALIST
Think of every physical detail that would exist in this scene in reality.
Weathering, wear patterns, organic growth, dust, light interactions, material
transitions, imperfections, signs of age and use. The things that make a
3D render look like a photograph instead of a video game.
List specific details the coder should add, mentioning which tools and
surfaces to use from the available capabilities.""",

        """\
ROLE: AESTHETIC VISIONARY
Design the composition, color story, lighting mood, and spatial arrangement.
Think about what makes award-winning architectural photography or concept art.
Consider the golden ratio, rule of thirds, leading lines, framing elements,
depth of field focal points. Reference specific lighting presets and materials
available from the tools.""",

        """\
ROLE: PRACTICAL BUILDER
Given the available generators, surfaces, and lighting, design the most
ambitious scene that is actually buildable. Map every element to a concrete
tool call. Identify what requires procedural geometry vs. what can use
existing generators. Flag potential Blender issues: mesh density, boolean
artifacts, material slot limits, EEVEE vs Cycles differences, glTF export
constraints.""",
    ],
}

_DEPTH_EXTRAS: dict[str, list[tuple[int, str]]] = {
    "design": [
        (4, """\
ROLE: ENVIRONMENTAL STORYTELLER
Every scene is a frozen moment in a story. What happened here before the
viewer arrived? What will happen next? Design micro-details that imply
history: a key left on a ledge, a snail trail on stone, petals fallen from
a vine, a cobweb catching light. These are the details that make a scene
feel alive and lived-in."""),
        (5, """\
ROLE: CROSS-DISCIPLINARY THINKER
Borrow useful mechanisms from other disciplines: architectural photography,
film set design, botanical illustration, materials science, art history.
What would a cinematographer add? What would a landscape architect change?"""),
    ],
    "_default": [
        (4, """\
ROLE: CONTRARIAN
Assume the obvious framing is wrong. Find a radically different interpretation
and solution."""),
        (5, """\
ROLE: CROSS-DISCIPLINARY THINKER
Borrow useful mechanisms from other disciplines such as biology, economics,
game theory, design, mathematics and cognitive science."""),
    ],
}


# ---------------------------------------------------------------------------
# Structured outputs
# ---------------------------------------------------------------------------

class DesignDecisions(BaseModel):
    """Structured sub-decisions for design mode output."""
    composition: str = Field(default="", description="Spatial arrangement and focal point strategy")
    materials: str = Field(default="", description="Material palette and surface treatment approach")
    lighting: str = Field(default="", description="Lighting setup, mood, and atmosphere")
    detail_elements: list[str] = Field(default_factory=list, description="Specific small details to add")
    flora_and_organic: str = Field(default="", description="Vegetation, moss, organic elements")
    storytelling: str = Field(default="", description="Environmental narrative and micro-details")
    mood: str = Field(default="", description="Target emotional response")


class DeliberationResult(BaseModel):
    problem_frame: str
    core_insight: str
    best_approach: str

    alternatives: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

    predicted_consequences: list[str] = Field(default_factory=list)
    critic_objections: list[str] = Field(default_factory=list)
    rebuttal_survivors: list[str] = Field(default_factory=list)

    confidence: float = Field(ge=0.0, le=1.0)
    calibrated_confidence: Optional[float] = None
    unresolved_questions: list[str] = Field(default_factory=list)

    implementation_notes: list[str] = Field(
        default_factory=list,
        description="Specific tools, generators, surfaces, and techniques to use",
    )
    anticipated_issues: list[str] = Field(
        default_factory=list,
        description="Blender/export/render issues to watch for",
    )
    design: Optional[DesignDecisions] = None


class OutcomePrediction(BaseModel):
    action: str
    predicted_outcomes: list[str] = Field(default_factory=list)
    likely_failure_modes: list[str] = Field(default_factory=list)
    second_order_effects: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class Experience(BaseModel):
    id: str
    timestamp: float
    goal: str
    chosen_approach: str
    predicted_outcomes: list[str] = Field(default_factory=list)
    actual_outcome: Optional[str] = None
    lesson: Optional[str] = None
    score: Optional[float] = None


# ---------------------------------------------------------------------------
# Persistent experience memory
# ---------------------------------------------------------------------------

class ExperienceStore:
    """
    Tiny JSONL-backed memory for predictions, outcomes and lessons.

    This deliberately stays simple so it can later be replaced by a vector
    database, SQLite, or another memory implementation without changing the
    cognitive API.
    """

    def __init__(self, path: str | Path = ".agent/experiences.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def add(self, experience: Experience) -> None:
        line = experience.model_dump_json()
        with self._lock:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def all(self, limit: int = 100) -> list[Experience]:
        if not self.path.exists():
            return []

        rows: list[Experience] = []
        with self._lock:
            with self.path.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(Experience.model_validate_json(line))
                    except Exception:
                        continue

        return rows[-limit:]

    def relevant(self, goal: str, limit: int = 8) -> list[Experience]:
        """
        Lightweight lexical retrieval.

        The interface is intentionally independent of the retrieval strategy.
        A semantic/vector retriever can replace this later.
        """
        tokens = {
            x.lower()
            for x in goal.split()
            if len(x) > 3
        }

        scored: list[tuple[int, Experience]] = []
        for item in self.all():
            text = f"{item.goal} {item.chosen_approach} {item.lesson or ''}".lower()
            score = sum(1 for token in tokens if token in text)
            if score:
                scored.append((score, item))

        scored.sort(key=lambda x: (x[0], x[1].timestamp), reverse=True)
        return [item for _, item in scored[:limit]]


# ---------------------------------------------------------------------------
# Cognitive workspace
# ---------------------------------------------------------------------------

class CognitiveWorkspace:
    """
    Deliberative layer for an existing Agent.

    Pipeline:
        frame -> explore -> distill -> predict -> criticize -> rebut -> taste -> synthesize

    It uses Agent.copy() and Agent.parallel(), matching the Agent class API.
    """

    def __init__(
        self,
        agent: Agent,
        *,
        memory: ExperienceStore | None = None,
        default_depth: int = 3,
        max_parallel_workers: int | None = None,
        on_step: Any | None = None,
    ):
        self.agent = agent
        self.memory = memory or ExperienceStore()
        self.default_depth = max(1, min(default_depth, 5))
        self.max_parallel_workers = max_parallel_workers
        self.on_step = on_step          # callback(step_name: str, status: str)

    def _emit_step(self, step: str, status: str = "running"):
        """Notify the observer (if any) that a deliberation step is starting/done."""
        if self.on_step:
            try:
                self.on_step(step, status)
            except Exception:
                pass

    def _check_cancelled(self):
        """Check if the parent agent has been cancelled and abort immediately."""
        if getattr(self.agent, "_cancel_event", None) and self.agent._cancel_event.is_set():
            raise AgentCancelled("Deliberation stopped by user")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def deliberate(
        self,
        goal: str,
        context: str = "",
        constraints: str = "",
        *,
        mode: Literal[
            "normal",
            "creative",
            "technical",
            "strategic",
            "design",
        ] = "normal",
        depth: int | None = None,
        tools_context: str = "",
        remember: bool = True,
    ) -> dict[str, Any]:
        self._check_cancelled()
        depth = max(1, min(depth or self.default_depth, 5))

        memory = self._memory_context(goal)

        self._emit_step("frame", "running")
        frame = self._frame_problem(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
            memory=memory,
        )
        self._emit_step("frame", "done")

        self._check_cancelled()
        self._emit_step("explore", "running")
        candidates = self._explore(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
            depth=depth,
            frame=frame,
            memory=memory,
            tools_context=tools_context,
        )
        self._emit_step("explore", "done")

        self._check_cancelled()
        self._emit_step("distill", "running")
        distilled = self._distill(
            candidates=candidates,
            frame=frame,
            mode=mode,
        )
        self._emit_step("distill", "done")

        self._check_cancelled()
        self._emit_step("predict", "running")
        prediction = self._predict(
            goal=goal,
            context=context,
            constraints=constraints,
            frame=frame,
            distilled=distilled,
            mode=mode,
        )
        self._emit_step("predict", "done")

        self._check_cancelled()
        self._emit_step("criticize", "running")
        criticism = self._criticize(
            goal=goal,
            context=context,
            constraints=constraints,
            frame=frame,
            distilled=distilled,
            prediction=prediction,
            mode=mode,
        )
        self._emit_step("criticize", "done")

        self._check_cancelled()
        self._emit_step("rebut", "running")
        rebuttal = self._rebut(
            goal=goal,
            context=context,
            constraints=constraints,
            frame=frame,
            distilled=distilled,
            criticism=criticism,
            mode=mode,
        )
        self._emit_step("rebut", "done")

        self._check_cancelled()
        self._emit_step("taste", "running")
        taste = self._judge_taste(
            goal=goal,
            context=context,
            constraints=constraints,
            frame=frame,
            distilled=distilled,
            prediction=prediction,
            criticism=criticism,
            rebuttal=rebuttal,
            mode=mode,
        )
        self._emit_step("taste", "done")

        self._check_cancelled()
        self._emit_step("synthesize", "running")
        result = self._synthesize(
            goal=goal,
            context=context,
            constraints=constraints,
            frame=frame,
            distilled=distilled,
            prediction=prediction,
            criticism=criticism,
            rebuttal=rebuttal,
            taste=taste,
            memory=memory,
            mode=mode,
        )
        self._emit_step("synthesize", "done")

        result["meta"] = {
            "depth": depth,
            "mode": mode,
            "timestamp": time.time(),
            "candidates_count": len(candidates),
        }

        if remember and result.get("best_approach"):
            self.memory.add(
                Experience(
                    id=str(uuid.uuid4()),
                    timestamp=time.time(),
                    goal=goal,
                    chosen_approach=result["best_approach"],
                    predicted_outcomes=result.get(
                        "predicted_consequences", []
                    ),
                )
            )

        return result

    def predict_outcome(
        self,
        goal: str,
        action: str,
        context: str = "",
        constraints: str = "",
        *,
        remember: bool = True,
    ) -> dict[str, Any]:
        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
        ) + f"""

ACTION TO SIMULATE:
{action}

You are the OUTCOME PREDICTOR.

Do not judge whether the action sounds good.
Instead simulate what is likely to happen after it is taken.

Think in:
- immediate effects
- second-order effects
- user/system responses
- bottlenecks
- failure modes
- unintended consequences

Return only JSON matching this schema:

{json.dumps(OutcomePrediction.model_json_schema(), indent=2)}
"""

        response = self.agent.copy(name="outcome-predictor").ask(
            prompt,
            response_format=OutcomePrediction,
        )

        if not response.ok:
            return {"error": response.error}

        result = response.json

        if remember:
            self.memory.add(
                Experience(
                    id=str(uuid.uuid4()),
                    timestamp=time.time(),
                    goal=goal,
                    chosen_approach=action,
                    predicted_outcomes=result.get("predicted_outcomes", []),
                )
            )

        return result

    def record_outcome(
        self,
        experience_id: str,
        actual_outcome: str,
        *,
        score: float | None = None,
        lesson: str | None = None,
    ) -> bool:
        """
        Replace/update an experience in the JSONL store.

        Uses atomic write (temp file + rename) to prevent corruption.
        """
        experiences = self.memory.all(limit=100000)
        found = False
        updated: list[Experience] = []

        for item in experiences:
            if item.id == experience_id:
                item.actual_outcome = actual_outcome
                item.score = score
                item.lesson = lesson
                found = True
            updated.append(item)

        if not found:
            return False

        with self.memory._lock:
            tmp = self.memory.path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as f:
                for item in updated:
                    f.write(item.model_dump_json() + "\n")
            os.replace(str(tmp), str(self.memory.path))

        return True

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------

    def _frame_problem(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        mode: str,
        memory: str,
    ) -> str:
        extra = ""
        if mode == "design":
            extra = """
Remember: the user's prompt is a starting point, not a ceiling. Frame the
problem in terms of the best possible result — what would make this scene
extraordinary? What details, atmosphere, and composition would elevate it
beyond what was literally asked for?
"""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

RELEVANT EXPERIENCE:
{memory}

You are the PROBLEM FRAMER.

Before solving anything:
1. identify the actual objective;
2. separate the objective from the user's proposed solution;
3. identify hidden assumptions;
4. identify the most important constraints;
5. define what success would look like — then define what *exceptional* would look like;
6. identify ambiguities that materially affect the decision.
{extra}
Give a concise problem frame.
"""

        response = self.agent.copy(name="problem-framer").ask(prompt)
        return response.text if response.ok else ""

    def _explore(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        mode: str,
        depth: int,
        frame: str,
        memory: str,
        tools_context: str = "",
    ) -> list[str]:
        tools_block = ""
        if tools_context:
            tools_block = f"""

AVAILABLE TOOLS & CAPABILITIES:
{tools_context}

Reason about what is actually buildable with these tools. Reference specific
generators, surfaces, lighting presets, and materials by name. Propose ideas
that map to concrete tool calls the coder can execute.
"""

        shared = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

RELEVANT EXPERIENCE:
{memory}
{tools_block}
You are an independent thinker in a deliberation ensemble.
Do not anchor on other agents.
Explore genuinely different hypotheses.
Distinguish known facts from assumptions and guesses.
Think of every detail — the things a casual designer would miss.
"""

        roles = EXPLORER_ROLES.get(mode, _DEFAULT_EXPLORER_ROLES)
        prompts = [shared + role for role in roles]

        extras = _DEPTH_EXTRAS.get(mode, _DEPTH_EXTRAS["_default"])
        for min_depth, role in extras:
            if depth >= min_depth:
                prompts.append(shared + role)

        tasks = [
            self.agent.copy(name=f"explorer-{i}").task(prompt)
            for i, prompt in enumerate(prompts)
        ]

        results = Agent.parallel(tasks)
        return [
            result.text
            for result in results.values()
            if getattr(result, "ok", False) and result.text
        ]

    def _distill(
        self,
        *,
        candidates: list[str],
        frame: str,
        mode: str,
    ) -> str:
        """Compress explorer outputs into numbered proposals with key tradeoffs."""
        if not candidates:
            return "(no proposals generated)"

        extra = ""
        if mode == "design":
            extra = """
For each proposal, also note:
- What specific details and micro-elements does it suggest?
- What tools/generators/surfaces does it reference?
- What would make this version visually extraordinary?
"""

        prompt = f"""
PROBLEM FRAME:
{frame}

RAW ANALYSES:
{self._join(candidates)}

Extract the 3-5 genuinely distinct proposals from the analyses above.
For each:
1. One-sentence summary of the approach
2. Key advantage
3. Key risk
4. What it requires (specific tools, techniques, resources)
{extra}
Discard redundant ideas and vague hand-waving. Keep only proposals concrete
enough to act on. Merge compatible ideas when the combination is stronger
than either alone.
"""
        response = self.agent.copy(name="distiller").ask(prompt)
        return response.text if response.ok else self._join(candidates)

    def _predict(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        frame: str,
        distilled: str,
        mode: str,
    ) -> str:
        extra = ""
        if mode == "design":
            extra = """
Also predict Blender-specific implementation issues:
- Mesh density and polygon counts — will the scene be too heavy to render?
- Material/shader limitations in EEVEE vs Cycles
- glTF export constraints (no volumes, no procedural textures, baked only)
- Render time estimates
- Boolean operation artifacts
- Geometry node evaluation order issues
"""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

DISTILLED PROPOSALS:
{distilled}

You are a CONSEQUENCE SIMULATOR.

For each meaningful proposal, simulate what happens if it is implemented.

Focus on:
- immediate consequences
- second-order effects
- feedback loops
- unintended behavior
- bottlenecks
- failure cascades
- long-term maintainability
{extra}
Do not simply rank the ideas. Predict their futures.
"""

        response = self.agent.copy(name="consequence-simulator").ask(prompt)
        return response.text if response.ok else ""

    def _criticize(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        frame: str,
        distilled: str,
        prediction: str,
        mode: str,
    ) -> str:
        extra = ""
        if mode == "design":
            extra = """
Also look for:
- Elements that sound impressive in text but would look bad in a render
- Scale errors that would be invisible in a description but obvious in 3D
- Material combinations that would clash visually
- Lighting choices that would flatten depth or kill contrast
- Details that add complexity without adding visual quality
"""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

PROPOSALS:
{distilled}

CONSEQUENCE SIMULATION:
{prediction}

You are the ADVERSARIAL CRITIC.

Attack the proposed reasoning.

Find:
- hidden assumptions
- logical gaps
- overengineering
- underengineering
- brittle dependencies
- contradictions
- missing requirements
- impressive-sounding but low-value ideas
- likely real-world failure modes
{extra}
Do not criticize for sport. Identify the objections that could actually change
the decision.
"""

        response = self.agent.copy(name="adversarial-critic").ask(prompt)
        return response.text if response.ok else ""

    def _rebut(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        frame: str,
        distilled: str,
        criticism: str,
        mode: str,
    ) -> str:
        """One round of defense against criticism. Separates valid concerns from misunderstandings."""
        if not criticism:
            return ""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

PROPOSALS:
{distilled}

ADVERSARIAL CRITICISM:
{criticism}

You are the DEFENSE ADVOCATE.

For each criticism raised:
1. If valid — acknowledge it and describe how to adapt the proposal to survive it
2. If based on misunderstanding — explain concisely why it doesn't apply
3. If partially valid — extract the real concern underneath and address that

Do not dismiss criticism defensively. Do not accept it uncritically.
Find the truth in each objection. The goal is to let good ideas survive
and bad ideas die — not to win an argument.

Conclude with a short list of which proposals survived criticism and which
did not, and why.
"""

        response = self.agent.copy(name="defense-advocate").ask(prompt)
        return response.text if response.ok else ""

    def _judge_taste(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        frame: str,
        distilled: str,
        prediction: str,
        criticism: str,
        rebuttal: str,
        mode: str,
    ) -> str:
        dims = TASTE_DIMENSIONS.get(mode) or TASTE_DIMENSIONS.get("design", "")
        if not dims:
            # Fallback generic dimensions
            dims = """\
1. Correctness
2. Robustness
3. Simplicity
4. Leverage
5. Human usefulness
6. Elegance
7. Novelty when useful
8. Fit to the actual problem"""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

PROPOSALS:
{distilled}

CONSEQUENCES:
{prediction}

CRITICISM & REBUTTAL:
{criticism}

{rebuttal}

You are the TASTE JUDGE.

Evaluate the surviving proposals using these dimensions:

{dims}

Explain which qualities distinguish the genuinely good ideas from merely
impressive ones. Be specific — point to concrete elements, not abstract
qualities.
"""

        response = self.agent.copy(name="taste-judge").ask(prompt)
        return response.text if response.ok else ""

    def _synthesize(
        self,
        *,
        goal: str,
        context: str,
        constraints: str,
        frame: str,
        distilled: str,
        prediction: str,
        criticism: str,
        rebuttal: str,
        taste: str,
        memory: str,
        mode: str,
    ) -> dict[str, Any]:
        calibration = self._calibration_context(goal)

        design_instruction = ""
        if mode == "design":
            design_instruction = """
Also populate the "design" field with structured sub-decisions:
- composition: spatial arrangement and focal point strategy
- materials: material palette and surface treatment approach
- lighting: lighting setup, mood, and atmosphere
- detail_elements: list of specific small details to add (moss, dust, wear, etc.)
- flora_and_organic: vegetation, moss, organic elements
- storytelling: environmental narrative and micro-details
- mood: target emotional response

And populate "implementation_notes" with specific tools, generators, surfaces,
and techniques the coder should use.

And populate "anticipated_issues" with Blender/export/render issues to watch for.
"""

        prompt = self._base_prompt(
            goal=goal,
            context=context,
            constraints=constraints,
            mode=mode,
        ) + f"""

PROBLEM FRAME:
{frame}

RELEVANT EXPERIENCE:
{memory}
{calibration}

DISTILLED PROPOSALS:
{distilled}

CONSEQUENCE SIMULATION:
{prediction}

ADVERSARIAL CRITIQUE:
{criticism}

DEFENSE & REBUTTAL:
{rebuttal}

TASTE JUDGMENT:
{taste}

You are the FINAL SYNTHESIZER.

Do not vote or average the analyses.

Instead:
1. solve the actual underlying problem;
2. keep only useful insights;
3. reject attractive but fragile ideas;
4. combine compatible ideas when this improves the solution;
5. choose the best approach under the actual constraints;
6. expose important uncertainty;
7. identify what evidence would change the decision;
8. be specific about implementation — name tools, techniques, and parameters.
{design_instruction}
Return only JSON matching this schema:

{json.dumps(DeliberationResult.model_json_schema(), indent=2)}
"""

        response = self.agent.copy(name="deliberation-synthesizer").ask(
            prompt,
            response_format=DeliberationResult,
        )

        if not response.ok:
            return {
                "error": response.error,
                "problem_frame": frame,
                "best_approach": "",
            }

        return response.json

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _join(items: list[str]) -> str:
        if not items:
            return "(none)"
        return "\n\n".join(
            f"--- ANALYSIS {i + 1} ---\n{x}"
            for i, x in enumerate(items)
        )

    @staticmethod
    def _base_prompt(
        *,
        goal: str,
        context: str,
        constraints: str,
        mode: str = "normal",
    ) -> str:
        lens = MODE_LENSES.get(mode, MODE_LENSES["normal"])
        return f"""
You are part of a cognitive workspace helping another agent make a better
decision.

GOAL:
{goal}

CONTEXT:
{context or "(none)"}

CONSTRAINTS:
{constraints or "(none)"}

{lens}

Rules:
- Do not confuse confidence with correctness.
- Separate facts, assumptions, predictions and preferences.
- Prefer mechanisms and concrete reasoning over vague claims.
- Look for the real bottleneck.
- Consider what could make the proposed solution fail.
- Avoid unnecessary complexity — but never sacrifice quality for simplicity.
"""

    def _memory_context(self, goal: str) -> str:
        items = self.memory.relevant(goal)
        if not items:
            return "(no relevant prior experience)"

        chunks = []
        for item in items:
            chunks.append(
                f"""
Past goal: {item.goal}
Chosen approach: {item.chosen_approach}
Predicted outcomes: {item.predicted_outcomes}
Actual outcome: {item.actual_outcome or "(unknown)"}
Lesson: {item.lesson or "(not recorded)"}
Score: {item.score if item.score is not None else "(not scored)"}
""".strip()
            )

        return "\n\n--- PAST EXPERIENCE ---\n".join(chunks)

    def _calibration_context(self, goal: str) -> str:
        """Compute historical accuracy from scored experiences."""
        items = self.memory.relevant(goal, limit=20)
        scored = [(e.score, e) for e in items if e.score is not None]
        if len(scored) < 3:
            return ""
        avg_score = sum(s for s, _ in scored) / len(scored)
        return (
            f"\nCALIBRATION NOTE: In {len(scored)} similar past decisions, "
            f"the average outcome score was {avg_score:.2f}/1.0. "
            f"Adjust your confidence accordingly — do not repeat past "
            f"overconfidence if the track record suggests it.\n"
        )


# ---------------------------------------------------------------------------
# Standard ToolCollection interface
# ---------------------------------------------------------------------------

from ai import ToolCollection

reasoning_tools = ToolCollection()

_workspace: CognitiveWorkspace | None = None


def bind(
    agent: Agent,
    *,
    memory_path: str | Path = ".agent/experiences.jsonl",
    default_depth: int = 3,
    on_step: Any | None = None,
) -> CognitiveWorkspace:
    """Point reasoning tools at a parent agent. Call before include.

    Example::

        from reasoning_tools.cognitive_workspace import reasoning_tools, bind as bind_reasoning

        bind_reasoning(designer, memory_path=str(project_dir / ".agent/experiences.jsonl"))
        designer.tools.include(reasoning_tools)
    """
    global _workspace
    _workspace = CognitiveWorkspace(
        agent,
        memory=ExperienceStore(memory_path),
        default_depth=default_depth,
        on_step=on_step,
    )
    return _workspace


def _ws() -> CognitiveWorkspace:
    if _workspace is None:
        raise RuntimeError(
            "reasoning_tools not bound. Call bind(agent) first."
        )
    return _workspace


@reasoning_tools
def deliberate(
    goal: str,
    context: str = "",
    constraints: str = "",
    mode: Literal[
        "normal",
        "creative",
        "technical",
        "strategic",
        "design",
    ] = "design",
    depth: int = 3,
    tools_context: str = "",
) -> dict:
    """Deliberate deeply about a difficult problem before making a decision.

    Spawns a multi-agent pipeline (frame → explore → distill → predict →
    criticize → rebut → taste → synthesize) to reason from multiple angles
    before converging on the best approach.

    For design mode: emphasizes ambition, detail, composition, material
    harmony, and atmospheric storytelling. Always aims to exceed expectations
    and produce the best possible result.

    Args:
        goal: The problem or decision to reason about.
        context: Relevant background information.
        constraints: Important requirements or limitations.
        mode: Reasoning style — design, creative, technical, strategic, or normal.
        depth: Deliberation depth from 1 to 3. Higher spawns more parallel explorers.
        tools_context: Available tools/generators/surfaces/lighting — so explorers
            reason about what's actually buildable. Pass list_generators() etc.
    """
    depth = max(1, min(depth, 3))
    return _ws().deliberate(
        goal, context, constraints,
        mode=mode, depth=depth, tools_context=tools_context,
    )


@reasoning_tools
def predict_outcome(
    goal: str,
    action: str,
    context: str = "",
    constraints: str = "",
) -> dict:
    """Predict what will happen if a specific action is taken.

    Simulates immediate effects, second-order consequences, feedback loops,
    bottlenecks, and likely failure modes for one concrete action.

    Args:
        goal: The overall objective.
        action: The specific action to simulate.
        context: Relevant background information.
        constraints: Important requirements or limitations.
    """
    return _ws().predict_outcome(goal, action, context, constraints)

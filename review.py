from __future__ import annotations
import re
from enum import Enum
from pydantic import BaseModel, Field


class ReviewVerdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"


class ReviewFinding(BaseModel):
    target: str = Field(
        ...,
        description="The file, metric id, deliverable id, or frame time with the issue (e.g. 'artifacts/report.md', 'm_cost', 'video_impact.mp4@1.2s')",
    )
    issue: str = Field(
        ...,
        description="Clear, evidence-based description of what is wrong or unverifiable",
    )
    fix: str = Field(
        ...,
        description="Exact, actionable instructions for the Worker to fix this issue",
    )


class Review(BaseModel):
    verdict: ReviewVerdict = Field(
        ...,
        description="PASS only if 0 blockers and 0 majors; FAIL if there are any blockers or majors",
    )
    round_number: int = Field(
        default=1,
        description="Current review iteration round",
    )
    summary: str = Field(
        default="",
        description="Executive summary of the audit findings and quality assessment",
    )
    blockers: list[ReviewFinding] = Field(
        default_factory=list,
        description="Hard failures: wrong physics, missing deliverables, fake numbers, broken rerun script",
    )
    majors: list[ReviewFinding] = Field(
        default_factory=list,
        description="Material issues: misleading charts, missing SI units, ungrounded claims, unconvincing evidence",
    )
    minors: list[str] = Field(
        default_factory=list,
        description="Small polish suggestions that do NOT block passing (e.g. formatting, label size)",
    )
    verified: list[str] = Field(
        default_factory=list,
        description="Short list of what was audited and confirmed correct so the Worker does not touch it",
    )

    @classmethod
    def model_json_schema(cls, *args, **kwargs) -> dict:
        """Ensure all properties are included in required for strict schema compliance."""
        schema = super().model_json_schema(*args, **kwargs)
        if "properties" in schema:
            schema["required"] = list(schema["properties"].keys())
        return schema

    @property
    def is_approved(self) -> bool:
        """True if review passed with zero blockers and zero majors."""
        return (
            self.verdict == ReviewVerdict.PASS
            and not self.blockers
            and not self.majors
        )

    @property
    def total_issues(self) -> int:
        """Total count of blocking and major issues."""
        return len(self.blockers) + len(self.majors)

    def to_markdown(self) -> str:
        """Generate a clean review.md markdown document for the experiment directory."""
        lines = [
            "# Review Audit",
            f"**Verdict:** {self.verdict.value}",
            f"**Round:** {self.round_number}",
        ]
        if self.summary:
            lines.append(f"\n## Summary\n{self.summary}\n")

        # Blockers
        lines.append("## Blockers")
        if not self.blockers:
            lines.append("None\n")
        else:
            for i, b in enumerate(self.blockers, 1):
                lines.append(f"{i}. **[{b.target}]** {b.issue}\n   - *Fix:* {b.fix}")
            lines.append("")

        # Majors
        lines.append("## Major Issues")
        if not self.majors:
            lines.append("None\n")
        else:
            for i, m in enumerate(self.majors, 1):
                lines.append(f"{i}. **[{m.target}]** {m.issue}\n   - *Fix:* {m.fix}")
            lines.append("")

        # Minors
        lines.append("## Minor Polish")
        if not self.minors:
            lines.append("None\n")
        else:
            for i, mn in enumerate(self.minors, 1):
                lines.append(f"{i}. {mn}")
            lines.append("")

        # Verified
        if self.verified:
            lines.append("## Verified & Confirmed Correct")
            for v in self.verified:
                lines.append(f"- {v}")
            lines.append("")

        return "\n".join(lines).strip() + "\n"


_VERDICT_RE = re.compile(r"verdict\W{0,6}(pass|fail)\b", re.IGNORECASE)


def parse_review(response, round_number: int) -> Review:
    """Turn a reviewer response into a Review. Never raises; anything unreadable is a FAIL (fail closed)."""
    data = getattr(response, "json", None)
    if data:
        try:
            review = Review(**data)
            review.round_number = round_number
            return review
        except Exception:
            pass  # malformed structured output: fall back to the text
    text = (getattr(response, "text", "") or "").strip()
    match = _VERDICT_RE.search(text)
    verdict = ReviewVerdict.PASS if match and match.group(1).lower() == "pass" else ReviewVerdict.FAIL
    return Review(verdict=verdict, round_number=round_number, summary=text[:4000])


def worker_feedback(review: Review, artifacts_rel: str) -> str:
    """The message that sends a failed review back to the Worker."""
    items: list[str] = []
    for b in review.blockers:
        items.append(f"- BLOCKER on [{b.target}]: {b.issue}\n  Action required: {b.fix}")
    for m in review.majors:
        items.append(f"- MAJOR on [{m.target}]: {m.issue}\n  Action required: {m.fix}")
    if not items:
        items.append(f"- The reviewer did not approve but listed no specific findings. Summary:\n  {review.summary or '(none)'}")
    text = "The Reviewer audited your deliverables and reported the following issues:\n\n" + "\n".join(items)
    if review.minors:
        text += "\n\nOptional polish (fix only if cheap, do not break anything):\n" + "\n".join(f"- {m}" for m in review.minors)
    if review.verified:
        text += "\n\nAlready verified correct (leave unchanged):\n" + "\n".join(f"- {v}" for v in review.verified)
    return text + f"\n\nAddress these issues, update the files in {artifacts_rel}, and confirm when complete."

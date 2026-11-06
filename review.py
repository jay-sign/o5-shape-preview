from __future__ import annotations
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

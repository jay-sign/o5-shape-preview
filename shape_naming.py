"""
Naming and filesystem utilities.

Nothing in here concerns the agent or the generation workflow — it lives apart
from shape.py so the workflow file stays readable. You almost never need to
touch this file; edit STOPWORDS if project folder names come out badly.
"""

from contextlib import contextmanager
from pathlib import Path
import os
import re
import unicodedata
import uuid

# Words stripped from a prompt when deriving a folder name. They carry no
# information about *what* was built, so dropping them leaves the distinctive
# nouns: "please create a highly detailed european town" -> "european_town".
STOPWORDS = frozenset({
    # Articles, conjunctions, prepositions
    "a", "an", "the", "and", "or", "but", "yet", "nor",
    "of", "to", "for", "from", "into", "onto", "upon", "with", "without",
    "within", "inside", "outside", "over", "under", "above", "below",
    "around", "through", "across", "between", "behind", "beside", "near",
    "toward", "towards", "after", "before", "during",
    "about", "at", "by", "in", "on", "via", "as",

    # Pronouns
    "i", "me", "my", "mine", "you", "your", "yours",
    "we", "our", "ours", "it", "its",
    "this", "that", "these", "those",

    # Auxiliary verbs
    "is", "are", "was", "were",
    "be", "been", "being",
    "has", "have", "had",
    "do", "does", "did",

    # Prompt verbs
    "create", "creating", "make", "making", "build", "building",
    "generate", "generating", "design", "designing",
    "write", "writing", "develop", "developing",
    "implement", "render", "construct", "craft",
    "produce", "draw", "show", "display",
    "give", "provide", "add", "include",
    "convert", "transform", "turn", "replace",
    "put", "place", "set",

    # Prompt fillers
    "please", "kindly", "help", "helpful",
    "can", "could", "would", "should", "will",
    "want", "need", "maybe", "perhaps",
    "lets", "let",
    "just", "really", "very", "try",
    "get", "use", "used",
    "something", "anything", "everything",
    "someone", "anyone",

    # Generic words
    "project", "app", "application", "system",
    "object", "item", "thing", "things", "stuff",

    # Weak descriptors
    "good", "nice", "cool", "awesome",
    "amazing", "beautiful", "simple", "basic",
    "detailed", "detail", "realistic",
    "high", "quality", "fully",

    # Generic prompt wording
    "feature", "featured", "featuring",
    "include", "including",
    "equipped", "filled",
    "called", "named", "known",
    "specifically", "actually",
    "where", "whose",

    # Quantifiers
    "some", "any", "many", "much",
    "few", "lot", "lots",
    "each", "every", "all", "both",

    # Conversation
    "like", "think", "know", "imagine", "suppose",
    "look", "looks", "looking",
    "feel", "feels",

    # Connectors
    "based", "inspired", "according", "using",
    "if", "then", "when", "while",
    "here", "there",
})

# Camera / framing boilerplate that obscures the real subject
FRAMING_PATTERNS = [
    r"\b(?:standing\s+)?(?:long\s+|close\s+up\s+|wide\s+|aerial\s+|cinematic\s+)?shot\s+of\s+(?:an?|the)?\b",
    r"\bview\s+of\s+(?:an?|the)?\b",
    r"\bpicture\s+of\s+(?:an?|the)?\b",
    r"\bphoto\s+of\s+(?:an?|the)?\b",
    r"\bscene\s+of\s+(?:an?|the)?\b",
    r"\bvideo\s+of\s+it\b",
    r"\bvideo\s+of\s+(?:an?|the)?\b",
]

# Command boilerplate
COMMAND_PREFIXES = [
    r"^(?:please\s+)?(?:can|could|would)\s+(?:we|you)?\s*(?:please\s+)?(?:make|create|build|generate|design|render|have)\s+(?:this|the|a|an)?\s*",
    r"^(?:please\s+)?(?:make|create|build|generate|design|render|have)\s+(?:this|the|a|an)?\s*",
    r"^(?:i\s+want\s+(?:you\s+to\s+|to\s+)?)(?:make|create|build|generate|have)\s+(?:this|the|a|an)?\s*",
    r"^(?:let\'?s\s+)?(?:make|create|build|generate|have)\s+(?:this|the|a|an)?\s*",
]

# Known styles that describe subjects
STYLE_WORDS = {
    "anime", "cyberpunk", "minimalist", "realistic", "lowpoly", "low_poly",
    "futuristic", "medieval", "scifi", "cartoon", "retro", "vintage", "voxel"
}

MAX_SLUG_WORDS = 3
MIN_WORD_LENGTH = 2


def extract_meaningful_tokens(prompt: str) -> list[str]:
    """Extract clean descriptive tokens, removing boilerplate and framing patterns."""
    if not prompt or not isinstance(prompt, str):
        return []

    # Unicode -> ASCII
    text = unicodedata.normalize("NFKD", prompt)
    text = text.encode("ascii", "ignore").decode("ascii").lower().strip()

    # Strip command boilerplate
    for pat in COMMAND_PREFIXES:
        text = re.sub(pat, "", text)

    # Strip framing/camera noise
    for pat in FRAMING_PATTERNS:
        text = re.sub(pat, " ", text)

    # Punctuation to spaces
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    raw_tokens = [w for w in text.split() if w not in STOPWORDS and len(w) >= MIN_WORD_LENGTH]

    # Drop filler meta-words
    meta_drop = {"style", "look", "quality", "mode", "thing", "stuff", "scene"}
    tokens = [w for w in raw_tokens if w not in meta_drop]
    return tokens


def project_slug(prompt: str, existing_projects: list[str] | set[str] | None = None) -> str:
    """
    Build a clean, human-readable 1:1 folder name from a prompt without random hashes.
    Example: 'minimalist style anime standing long shot of an rv' -> 'minimalist_anime_rv'
    """
    tokens = extract_meaningful_tokens(prompt)
    if not tokens:
        slug = "project"
    elif len(tokens) <= 3:
        slug = "_".join(tokens)
    else:
        styles = [t for t in tokens if t in STYLE_WORDS]
        non_styles = [t for t in tokens if t not in STYLE_WORDS]

        selected = []
        if styles:
            selected.append(styles[0])
        if non_styles:
            selected.extend(non_styles[:2] if len(selected) == 1 else non_styles[:3])
        slug = "_".join(selected[:3]) if selected else "_".join(tokens[:3])

    if not existing_projects:
        return slug

    existing = set(existing_projects)
    if slug not in existing:
        return slug

    counter = 2
    while f"{slug}_{counter}" in existing:
        counter += 1
    return f"{slug}_{counter}"


def experiment_slug(prompt: str, existing_experiments: list[str] | None = None) -> str:
    """
    Extract action/subject for an experiment: exp_01_<action_slug>.
    Zero middle dots, deterministic, clean sequential numbering.
    """
    # Split at conjunctions ("and", "then", ",") to capture the primary action
    first_clause = re.split(r"\b(?:and|then)\b|,", prompt or "", flags=re.IGNORECASE)[0]
    tokens = extract_meaningful_tokens(first_clause)
    if not tokens:
        tokens = extract_meaningful_tokens(prompt)

    action_slug = "_".join(tokens[:2]) if tokens else "action"

    # Compute next index based on existing experiment folders
    existing = existing_experiments or []
    max_idx = 0
    for exp_id in existing:
        m = re.match(r"^exp_(\d{2,})", str(exp_id))
        if m:
            try:
                max_idx = max(max_idx, int(m.group(1)))
            except ValueError:
                pass
    next_idx = max(max_idx + 1, len(existing) + 1)
    prefix = f"exp_{next_idx:02d}"

    return f"{prefix}_{action_slug}"


def extract_world_name_from_design(design_text: str) -> str | None:
    """
    Extract the clean world / environment title from a design.md file.
    Examples:
        # Environment Design Specification: "L'Osteria della Luce" -> L'Osteria della Luce
        # Comprehensive Design Plan: Stylized Anime European Town -> Stylized Anime European Town
    """
    if not design_text or not isinstance(design_text, str):
        return None
    for line in design_text.splitlines()[:15]:
        line = line.strip()
        if line.startswith("## Project:") or line.startswith("## Environment:"):
            cand = line.split(":", 1)[1].strip()
            if " — " in cand:
                cand = cand.split(" — ")[0].strip()
            elif " - " in cand:
                cand = cand.split(" - ")[0].strip()
            if len(cand) >= 3:
                return cand[:42].strip()

        if line.startswith("# "):
            title = line[2:].strip()
            # Check for quoted names
            m = re.search(r'["\']([^"\']{3,50})["\']', title)
            if m:
                return m.group(1).strip()
            # Strip standard document prefixes
            for prefix in [
                "Comprehensive Design Plan:",
                "Environment Design Specification:",
                "Environment Design Plan:",
                "3D Environment Design:",
                "Cinematic 3D Environment Design Document",
                "Cinematic 3D Environment Design:",
                "3D Environment Design Document",
                "Design Plan:",
                "Design Specification:",
                "Concept Design:",
            ]:
                if title.lower().startswith(prefix.lower()):
                    rem = title[len(prefix):].strip(" -:—")
                    if rem:
                        title = rem
                    break
            if " — " in title:
                title = title.split(" — ")[0].strip()
            elif " - " in title:
                title = title.split(" - ")[0].strip()
            if len(title) > 42:
                title = title[:42].rsplit(' ', 1)[0].strip()
            if len(title) >= 3 and not title.lower().endswith("design document"):
                return title
    return None


def derive_world_name(prompt: str) -> str:
    """
    Derive the 1:1 project/world slug from a user's prompt.
    Keeps folder name and displayed name in 100% pure parity.
    """
    if not prompt:
        return "project"
    return project_slug(prompt)



@contextmanager
def working_dir(path: Path):
    """
    Temporarily make `path` the process working directory.

    IMPORTANT: os.chdir() is process-global, so this is not isolation — it is a
    convenience that only holds while exactly one build runs at a time (which
    server.py enforces). Tools can still escape the project boundary via
    absolute paths.

    The long-term fix is for tools to take an explicit project_root and validate
    paths against it, rather than relying on the ambient cwd.
    """
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)

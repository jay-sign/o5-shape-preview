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

MAX_SLUG_WORDS = 5
MIN_WORD_LENGTH = 3


def project_slug(prompt: str) -> str:
    """
    Build a short, human-readable folder name from a prompt.

    The result is `<up to 5 keywords>__<6 hex chars>`. The random suffix means
    two builds from the same prompt never collide, so this is NOT a pure
    function of the prompt — don't use it to look an existing project back up.
    """
    # Unicode -> ASCII
    text = unicodedata.normalize("NFKD", prompt)
    text = text.encode("ascii", "ignore").decode("ascii")

    # Preserve separators before punctuation is stripped
    text = (
        text
        .replace("-", " ")
        .replace("/", " ")
        .replace("\\", " ")
        .replace("&", " and ")
        .lower()
    )

    text = re.sub(r"[^a-z0-9\s]", " ", text)    # drop remaining punctuation
    text = re.sub(r"\s+", " ", text).strip()    # collapse whitespace

    words: list[str] = []
    seen: set[str] = set()

    for word in text.split():
        if len(word) < MIN_WORD_LENGTH:
            continue
        if word in STOPWORDS:
            continue
        if word in seen:                        # also covers consecutive repeats
            continue
        seen.add(word)
        words.append(word)
        if len(words) == MAX_SLUG_WORDS:
            break

    slug = "_".join(words) if words else "project"
    return f"{slug}__{uuid.uuid4().hex[:6]}"


def extract_world_name_from_design(design_text: str) -> str | None:
    """
    Extract the clean world / environment title from a design.md file.
    Examples:
        # Environment Design Specification: "L'Osteria della Luce" -> L'Osteria della Luce
        # Comprehensive Design Plan: Stylized Anime European Town -> Stylized Anime European Town
    """
    if not design_text or not isinstance(design_text, str):
        return None
    for line in design_text.splitlines():
        line = line.strip()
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
                "Design Plan:",
                "Design Specification:",
                "Concept Design:",
            ]:
                if title.lower().startswith(prefix.lower()):
                    title = title[len(prefix):].strip()
            if " - " in title:
                title = title.split(" - ")[0].strip()
            if len(title) > 42:
                title = title[:42].rsplit(' ', 1)[0].strip()
            if len(title) >= 3:
                return title
    return None


def derive_world_name(prompt: str) -> str:
    """
    Derive an initial world/project identity from a user's prompt.
    Strips conversational preambles (e.g. 'can you test what happens when...',
    'what's the cheapest way to...', 'create a...') and extracts the core entity/action.
    """
    if not prompt:
        return "Untitled World"

    clean = prompt.strip()
    prefixes = [
        r"^(?:please\s+)?(?:can|could|would)\s+(?:we|you)?\s*(?:please\s+)?(?:test|check|simulate|see|find\s+out|analyze)\s+(?:what\s+happens\s+when\s+)?",
        r"^(?:what(?:\'s|\s+is)\s+the\s+(?:best|cheapest|fastest|most\s+effective|easiest|safest)\s+way\s+to\s+)",
        r"^(?:which\s+(?:one\s+of\s+these\s+|design\s+|tower\s+|structure\s+)?(?:survives|works|is\s+best)\s+)",
        r"^(?:please\s+)?(?:can|could|would)\s+(?:we|you)?\s*(?:please\s+)?(?:create|make|build|generate|design|render|construct|craft)\s+(?:a|an|the)?\s*",
        r"^(?:please\s+)?(?:create|make|build|generate|design|render|construct|craft)\s+(?:a|an|the)?\s*",
        r"^(?:let\'?s\s+)?(?:create|make|build|generate|design|test|simulate)\s+(?:a|an|the)?\s*",
        r"^(?:how\s+(?:would|can|could|to)\s+)?(?:a|an|the)?\s*",
        r"^(?:a|an|the)\s+",
    ]
    for pattern in prefixes:
        clean = re.sub(pattern, "", clean, flags=re.IGNORECASE).strip()

    # Split first sentence or clause
    first_clause = re.split(r"[,;.\n?]", clean)[0].strip()

    # Drop temporal / situational clauses (e.g. "in a quiet afternoon")
    cleaned_clause = re.sub(r'\s+(?:in|during|at|on)\s+(?:early|late|mid|warm|cold|quiet)?\s*(?:summer|winter|spring|autumn|fall|afternoon|morning|night|evening|dawn|dusk)\b.*$', '', first_clause, flags=re.IGNORECASE).strip()

    # Filter out filler stop words
    stop_words = {
        'what', 'when', 'how', 'which', 'who', 'why', 'where',
        'is', 'are', 'was', 'were', 'be', 'been', 'being',
        'has', 'have', 'had', 'do', 'does', 'did',
        'can', 'could', 'would', 'should', 'will',
        'happens', 'without', 'with', 'from', 'into', 'onto', 'on', 'in', 'at',
        'a', 'an', 'the', 'of', 'to', 'for', 'by', 'as',
        'these', 'this', 'that', 'those', 'it', 'its',
        'way', 'ways', 'best', 'cheapest', 'fastest',
    }
    words = [w for w in cleaned_clause.split() if w.lower() not in stop_words and len(w) > 1]
    if words:
        name = " ".join(words[:4]).title()
        if len(name) > 36:
            name = name[:36].rsplit(" ", 1)[0].strip()
        if len(name) >= 3:
            return name

    slug = project_slug(prompt)
    base = slug.split("__")[0].replace("_", " ").title()
    return base or "New World"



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

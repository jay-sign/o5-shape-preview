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

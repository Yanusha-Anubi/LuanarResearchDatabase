"""Cheap, dependency-free similarity between a project and existing work.

Deliberately simple: a token comparison of titles plus keyword overlap. It is
used to warn a student that their topic may already exist in the repository,
not to make an automatic judgement.
"""

from difflib import SequenceMatcher

from .models import Project

STOP_WORDS = {
    "a", "an", "and", "the", "of", "in", "on", "for", "to", "with", "by",
    "study", "analysis", "effect", "effects", "case", "using",
}


def _tokens(text):
    words = []
    for raw in text.lower().replace("/", " ").replace("-", " ").split():
        word = "".join(ch for ch in raw if ch.isalnum())
        if word and word not in STOP_WORDS:
            words.append(word)
    return words


def title_similarity(left, right):
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0

    sequence = SequenceMatcher(None, " ".join(left_tokens), " ".join(right_tokens))
    overlap = len(set(left_tokens) & set(right_tokens)) / len(set(left_tokens) | set(right_tokens))
    return round(max(sequence.ratio(), overlap), 3)


def keyword_similarity(left_names, right_names):
    left = {name.lower() for name in left_names}
    right = {name.lower() for name in right_names}
    if not left or not right:
        return 0.0
    return round(len(left & right) / len(left | right), 3)


def similar_projects(project, threshold=0.6, limit=5):
    """Return (project, score) pairs above the threshold, best first."""
    candidates = (
        Project.objects.filter(status=Project.Status.PUBLISHED)
        .exclude(pk=project.pk)
        .select_related("student__user", "academic_year", "research_field")
        .prefetch_related("keywords")
    )

    own_keywords = list(project.keywords.values_list("name", flat=True))
    scored = []
    for other in candidates:
        score = max(
            title_similarity(project.title, other.title),
            keyword_similarity(own_keywords, [k.name for k in other.keywords.all()]),
        )
        if score >= threshold:
            scored.append((other, score))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:limit]

"""Private offline review with pixel- and rubric-bound decisions."""

from base64 import b64encode
from dataclasses import asdict, dataclass
from html import escape

from .evidence import validate
from .records import check, digest, encode, identifier, sha

CRITERIA = ("placement", "region", "identity", "anatomy", "scene")


@dataclass(frozen=True)
class Decision:
    binding: str
    reviewer: str
    rubric: str
    hashes: tuple[str, ...]
    criterion: str
    outcome: str
    reason: str


def render(title, images):
    check(len(images) >= 3)
    html = ["<!DOCTYPE html><meta charset=utf-8><h1>" + escape(title) + "</h1>"]
    for label, data in images.items():
        validate("image.png", data)
        html.append(
            f'<figure><img alt="{escape(label)}" src="data:image/png;base64,{b64encode(data).decode()}"><figcaption>{escape(label)} {digest(data)}</figcaption></figure>'
        )
    return "".join(html + [f"<p>{key}</p>" for key in CRITERIA])


def approve(rows, *, binding, reviewers, rubric, hashes, calibrated):
    check(binding and rubric and len(hashes) >= 3 and calibrated is True)
    expected = tuple(sha(h) for h in hashes)
    decisions = {}
    for row in rows:
        check(
            row.binding == binding
            and identifier(row.reviewer) in reviewers
            and row.rubric == rubric
        )
        check(
            row.hashes == expected and row.reason.strip() and row.criterion in CRITERIA
        )
        check(
            row.criterion not in decisions
            and row.outcome in {"Yes", "No", "Unsure", "Not applicable"}
        )
        decisions[row.criterion] = asdict(row)
    check(set(decisions) == set(CRITERIA))
    return {
        "review_digest": digest(encode(decisions)),
        "accepted": all(d["outcome"] == "Yes" for d in decisions.values()),
        "decisions": decisions,
    }

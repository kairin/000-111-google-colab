"""Build private export manifests from independently reopened, current evidence."""

from .records import check, digest, encode, identifier, sha
from .review import approve


def build_export(
    rows,
    *,
    binding,
    version,
    permissions,
    read,
    verify_receipt,
    now,
    reviewers,
    rubric,
    calibrated,
    prior=None,
):
    check(
        binding and rows and type(now) is int and type(version) is int and version > 0
    )
    if prior is not None:
        check(
            digest(encode({k: v for k, v in prior.items() if k != "digest"}))
            == prior["digest"]
        )
        check(prior["binding"] == binding and version > prior["version"])
    groups = []
    records = {}
    for row in rows:
        key = identifier(row["id"])
        check(key not in records and row["binding"] == binding)
        check(row["split"] in {"train", "validation", "test"})
        hashes = tuple(sha(h) for h in row["hashes"])
        check(verify_receipt(binding, key, sha(row["receipt"]), hashes) is True)
        check(len(hashes) >= 3 and row["subjects"] and row["ancestors"])
        lineage = {"person:" + identifier(s) for s in row["subjects"]}
        lineage.update("ancestor:" + identifier(a) for a in row["ancestors"])
        lineage.update("hash:" + h for h in hashes)
        lineage.add("ancestor:" + key)
        revisions = {}
        for h in hashes:
            check(digest(read(binding, h)) == h)
        for h in hashes[:-1]:
            permit = permissions[h]
            check(
                permit["binding"] == binding
                and permit["training"] is True
                and permit["withdrawn"] is False
                and type(permit["expires"]) is int
                and permit["expires"] > now
            )
            lineage.add("person:" + identifier(permit["subject"]))
            revisions[h] = identifier(permit["revision"])
        result = approve(
            row["decisions"],
            binding=binding,
            reviewers=reviewers,
            rubric=rubric,
            hashes=hashes,
            calibrated=calibrated,
        )
        check(result["accepted"])
        split = row["split"]
        for tokens, other in list(groups):
            if tokens & lineage:
                check(other == split)
                lineage.update(tokens)
                groups.remove((tokens, other))
        groups.append((lineage, split))
        records[key] = {
            "split": split,
            "hashes": hashes,
            "permissions": revisions,
            "receipt": sha(row["receipt"]),
            "review": result["review_digest"],
        }
    assignments = {token: split for tokens, split in groups for token in tokens}
    if prior:
        for token, split in prior["assignments"].items():
            check(assignments.setdefault(token, split) == split)
    manifest = {
        "version": version,
        "binding": binding,
        "records": records,
        "assignments": assignments,
    }
    return {**manifest, "digest": digest(encode(manifest))}

"""Keep the final current-source CI round tied to its exact producer commit."""


def required_commit(event, environment, checked_out_commit):
    final = (
        (event.get('head_commit') or {})
        .get('message', '')
        .startswith('Phase 2D-5e final:')
    )
    sha = environment.get('GITHUB_SHA')
    # Explicit historical RED checkouts keep their historical source binding.
    if final and checked_out_commit == sha:
        if (
            not isinstance(sha, str)
            or len(sha) != 40
            or any(c not in '0123456789abcdef' for c in sha)
        ):
            raise ValueError('Final native CI requires a valid exact commit')
        return sha
    return None


def artifact_commit_matches(item, required):
    return (
        required is None or (item.get('workflow_run') or {}).get('head_sha') == required
    )

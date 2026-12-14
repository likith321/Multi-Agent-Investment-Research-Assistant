"""Decides whether a criticised report goes back for revision or the run ends.
Reads the parsed critic verdict (never substring-matches free text) and
allows at most 2 revisions so a bad report cannot loop forever.
"""


def review_router(state):
    """Return 'report_writer' for another pass, else 'end'."""
    if state.revision_count >= 2:
        return "end"  # cap: stop even if the critic still wants changes
    verdict = (state.critic_json or {}).get("verdict", "APPROVED")
    return "report_writer" if verdict == "REVISE" else "end"

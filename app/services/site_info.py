"""Site-wide values shown on every page (the footer of ``base.html``)."""
from app.models import now_kst


def current_year() -> int:
    """Return the current year in Korea, for the footer's copyright line.

    ``app.main`` puts this function on ``app.state`` and ``base.html`` calls it
    on each render, so the footer does not keep the year the server started in.

    Returns:
        The four-digit year in KST.
    """
    return now_kst().year

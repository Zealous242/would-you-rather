# Where a player's place in the game is kept in their browser session.
SEEN_KEY = "seen_questions"
# The question on the player's screen: {"id": ..., "answered": ...}
CURRENT_KEY = "current_question"


def player(request):
    """The fields identifying a player's records: an account or a guest session."""
    if request.user.is_authenticated:
        return {"user": request.user}
    return {"user": None, "session_key": request.session.session_key or ""}

def player(request):
    """The fields identifying a player's records: an account or a guest session."""
    if request.user.is_authenticated:
        return {"user": request.user}
    return {"user": None, "session_key": request.session.session_key or ""}

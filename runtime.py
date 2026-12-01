"""Best-effort UI notifications, scoped to the executing ComfyUI browser session."""


def progress_reporter(node_id):
    if node_id is None:
        return lambda *args, **kwargs: None
    try:
        from server import PromptServer
        server = PromptServer.instance
        session = server.client_id
        if not session:
            return lambda *args, **kwargs: None
    except (ImportError, AttributeError):
        return lambda *args, **kwargs: None

    def notify(stage, message, job_id=""):
        try:
            # Never broadcast job identifiers to other connected clients.
            server.send_sync("dreamax.progress", {"node": str(node_id), "stage": stage,
                             "message": message, "job_id": str(job_id)}, sid=session)
        except Exception:
            # A disconnected browser must not hide or repeat a paid generation.
            pass
    return notify

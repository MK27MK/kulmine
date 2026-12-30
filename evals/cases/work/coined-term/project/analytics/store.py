from datetime import date


def events_on(day: date) -> list[dict]:
    """The events recorded on `day`, in arrival order; a retried client can send the same event twice."""
    raise NotImplementedError("connects to the event store in production")

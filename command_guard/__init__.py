"""Token-aware shell and SSH command safety guard."""

__all__ = ["GuardDecision", "Policy", "evaluate_command", "load_policy"]


def __getattr__(name: str):
    if name in __all__:
        from command_guard import guard

        return getattr(guard, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

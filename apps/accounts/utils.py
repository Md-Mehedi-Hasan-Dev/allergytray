from apps.common.state_machine import TransitionContext


def ctx_for(user, reason: str = "", entity_version: int = 1, **metadata) -> TransitionContext:
    """Build a transition context carrying ALL of the user's roles (a user may hold several)."""
    roles = tuple(user.role_names()) if getattr(user, "is_authenticated", False) else ()
    if getattr(user, "is_superuser", False) and "admin" not in roles:
        roles = roles + ("admin",)
    return TransitionContext(actor_id=getattr(user, "id", None), actor_role=roles[0] if roles else "", actor_roles=roles,
                             reason=reason, entity_version=entity_version, metadata=metadata or None)

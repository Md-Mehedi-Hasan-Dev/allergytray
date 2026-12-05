from rest_framework.permissions import BasePermission


class HasRole(BasePermission):
    required_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        roles = set(self.required_roles) or set(getattr(view, "required_roles", ()))
        if not roles:
            return True
        return any(request.user.has_role(r) for r in roles)


class HasPermissionCode(BasePermission):
    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        code = getattr(view, "required_permission", None)
        if not code:
            return True
        return code in request.user.permission_codes()


class IsPhysician(HasRole):
    required_roles = ("physician", "admin")


class IsDietitian(HasRole):
    required_roles = ("dietitian", "admin")


class IsClinicalStaff(HasRole):
    required_roles = ("physician", "dietitian", "nurse", "admin")


class IsKitchenStaff(HasRole):
    required_roles = ("kitchen", "admin")


# ---------------------------------------------------------------------------------------------------------
# Role-based access for whole views. Declare on the view:
#     permission_classes = [RoleAccess];  write_roles = CLINICIANS (None = any authenticated user);  read_roles = None
# Superusers always pass. Roles are the names in apps.accounts.models.RoleName.
# ---------------------------------------------------------------------------------------------------------
ADMIN = ("admin",)
PHYSICIANS = ("physician", "admin")
CLINICIANS = ("physician", "dietitian", "admin")                 # may change clinical records
CARE_TEAM = ("physician", "dietitian", "nurse", "admin")          # may record observations
KITCHEN = ("kitchen", "dietitian", "admin")
AUDIT_READERS = ("auditor", "physician", "admin")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


class RoleAccess(BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        roles = getattr(view, "read_roles", None) if request.method in SAFE_METHODS else getattr(view, "write_roles", None)
        if roles is None:
            return True
        return any(user.has_role(r) for r in roles)


def user_has_any_role(user, roles) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or any(user.has_role(r) for r in roles)))

from django.contrib.auth import authenticate
from rest_framework import serializers

from apps.accounts.models import Department, Permission, Role, User, UserRole


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ("id", "code", "name", "description")


class RoleSerializer(serializers.ModelSerializer):
    permissions = PermissionSerializer(many=True, read_only=True)

    class Meta:
        model = Role
        fields = ("id", "name", "display_name", "description", "permissions", "is_active")


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ("id", "name", "code", "description", "is_active")


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "employee_id",
            "department",
            "department_name",
            "phone",
            "is_clinical",
            "is_active",
            "roles",
            "permissions",
        )
        read_only_fields = ("id", "roles", "permissions")

    def get_roles(self, obj: User) -> list[str]:
        return obj.role_names()

    def get_permissions(self, obj: User) -> list[str]:
        return sorted(obj.permission_codes())


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["email"],
            password=attrs["password"],
        )
        if not user:
            # AbstractUser authenticate uses USERNAME_FIELD; ensure backend gets email
            user = authenticate(
                request=self.context.get("request"),
                email=attrs["email"],
                password=attrs["password"],
            )
        if not user:
            # Fallback explicit check for email-based auth backends
            try:
                candidate = User.objects.get(email__iexact=attrs["email"])
            except User.DoesNotExist:
                raise serializers.ValidationError("Invalid credentials")
            if not candidate.check_password(attrs["password"]):
                raise serializers.ValidationError("Invalid credentials")
            user = candidate
        if not user.is_active:
            raise serializers.ValidationError("Account is inactive")
        attrs["user"] = user
        return attrs


class UserRoleAssignSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserRole
        fields = ("id", "user", "role", "is_active")

"""Users, roles, permissions, departments, hospital settings."""
from __future__ import annotations

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class RoleName(models.TextChoices):
    ADMIN = "admin", "Administrator"
    PHYSICIAN = "physician", "Physician"
    DIETITIAN = "dietitian", "Dietitian"
    NURSE = "nurse", "Nurse"
    KITCHEN = "kitchen", "Kitchen Staff"
    AUDITOR = "auditor", "Auditor"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        user = self.model(email=email, username=extra.pop("username", email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email: str, password: str | None = None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra)


class Department(UUIDModel, TimeStampedModel):
    name = models.CharField(max_length=128, unique=True)
    code = models.CharField(max_length=32, unique=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "departments"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Permission(UUIDModel, TimeStampedModel):
    code = models.CharField(max_length=128, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")

    class Meta:
        db_table = "permissions"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Role(UUIDModel, TimeStampedModel):
    name = models.CharField(max_length=64, unique=True, choices=RoleName.choices)
    display_name = models.CharField(max_length=128)
    description = models.TextField(blank=True, default="")
    permissions = models.ManyToManyField(Permission, through="RolePermission", related_name="roles")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "roles"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.display_name


class RolePermission(UUIDModel, TimeStampedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="permission_roles")

    class Meta:
        db_table = "role_permissions"
        unique_together = ("role", "permission")


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    employee_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="users"
    )
    phone = models.CharField(max_length=32, blank=True, default="")
    is_clinical = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    objects = UserManager()

    class Meta:
        db_table = "users"
        ordering = ["email"]

    def __str__(self) -> str:
        return self.email

    def role_names(self) -> list[str]:
        return list(self.user_roles.filter(is_active=True).values_list("role__name", flat=True))

    def has_role(self, role_name: str) -> bool:
        return self.user_roles.filter(is_active=True, role__name=role_name).exists()

    def permission_codes(self) -> set[str]:
        # Role <- UserRole uses related_name "user_assignments" (not "user_roles")
        return set(
            Permission.objects.filter(
                permission_roles__role__user_assignments__user=self,
                permission_roles__role__user_assignments__is_active=True,
            ).values_list("code", flat=True)
        )


class UserRole(UUIDModel, TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_assignments")
    is_active = models.BooleanField(default=True)
    assigned_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="role_assignments_made"
    )

    class Meta:
        db_table = "user_roles"
        unique_together = ("user", "role")


class HospitalSetting(UUIDModel, TimeStampedModel):
    key = models.CharField(max_length=128, unique=True)
    value = models.JSONField(default=dict)
    description = models.TextField(blank=True, default="")
    is_sensitive = models.BooleanField(default=False)

    class Meta:
        db_table = "hospital_settings"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key

from django.core.management.base import BaseCommand

from apps.accounts.models import Permission, Role, RoleName


DEFAULT_PERMISSIONS = [
    ("patient.read", "Read patients"),
    ("patient.write", "Write patients"),
    ("allergy.verify", "Verify allergies"),
    ("ingredient.write", "Manage ingredients"),
    ("meal.write", "Manage meals"),
    ("verification.run", "Run verification"),
    ("diet_plan.write", "Create diet plans"),
    ("diet_plan.approve", "Approve diet plans"),
    ("clinical_rules.write", "Configure clinical rules"),
    ("audit.read", "Read audit logs"),
]

ROLE_PERMISSIONS = {
    RoleName.ADMIN: [p[0] for p in DEFAULT_PERMISSIONS],
    RoleName.PHYSICIAN: [
        "patient.read",
        "patient.write",
        "allergy.verify",
        "verification.run",
        "diet_plan.approve",
        "audit.read",
    ],
    RoleName.DIETITIAN: [
        "patient.read",
        "patient.write",
        "ingredient.write",
        "meal.write",
        "verification.run",
        "diet_plan.write",
    ],
    RoleName.NURSE: ["patient.read", "verification.run"],
    RoleName.KITCHEN: ["meal.write", "verification.run"],
    RoleName.AUDITOR: ["audit.read", "patient.read"],
}


class Command(BaseCommand):
    help = "Seed roles and permissions"

    def handle(self, *args, **options):
        perm_map = {}
        for code, name in DEFAULT_PERMISSIONS:
            perm, _ = Permission.objects.get_or_create(code=code, defaults={"name": name})
            perm_map[code] = perm
        for role_name, codes in ROLE_PERMISSIONS.items():
            role, _ = Role.objects.get_or_create(
                name=role_name,
                defaults={"display_name": role_name.label if hasattr(role_name, "label") else role_name},
            )
            if not role.display_name:
                role.display_name = str(role_name)
                role.save(update_fields=["display_name"])
            role.permissions.set([perm_map[c] for c in codes if c in perm_map])
        self.stdout.write(self.style.SUCCESS("Roles and permissions seeded"))

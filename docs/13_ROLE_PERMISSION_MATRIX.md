# Role and Permission Matrix

| Permission | Admin | Physician | Dietitian | Nurse | Kitchen | Auditor |
|------------|:-----:|:---------:|:---------:|:-----:|:-------:|:-------:|
| patient.read | ✓ | ✓ | ✓ | ✓ | | ✓ |
| patient.write | ✓ | ✓ | ✓ | | | |
| allergy.verify | ✓ | ✓ | | | | |
| ingredient.write | ✓ | | ✓ | | | |
| meal.write | ✓ | | ✓ | | ✓ | |
| verification.run | ✓ | ✓ | ✓ | ✓ | ✓ | |
| diet_plan.write | ✓ | | ✓ | | | |
| diet_plan.approve | ✓ | ✓ | | | | |
| clinical_rules.write | ✓ | | | | | |
| audit.read | ✓ | ✓ | | | | ✓ |

Object-level checks: physicians/dietitians scoped to assigned patients where implemented in views/services.

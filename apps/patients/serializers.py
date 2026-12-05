from rest_framework import serializers

from apps.patients.models import (
    Patient, PatientAdmission, PatientDietaryRestriction, PatientMedicalCondition, PatientMedicalHistory, PatientNutritionTarget, PatientPreference,
)


class _Base(serializers.ModelSerializer):
    class Meta:
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class PatientMedicalConditionSerializer(_Base):
    class Meta(_Base.Meta):
        model = PatientMedicalCondition
        read_only_fields = ("id", "patient", "recorded_by", "created_at", "updated_at")


class PatientMedicalHistorySerializer(_Base):
    class Meta(_Base.Meta):
        model = PatientMedicalHistory


class PatientDietaryRestrictionSerializer(_Base):
    class Meta(_Base.Meta):
        model = PatientDietaryRestriction
        read_only_fields = ("id", "patient", "prescribed_by", "created_at", "updated_at")


class PatientNutritionTargetSerializer(_Base):
    is_approved = serializers.SerializerMethodField()

    class Meta(_Base.Meta):
        model = PatientNutritionTarget
        read_only_fields = ("id", "patient", "approved_by", "created_at", "updated_at")

    def get_is_approved(self, obj):
        return obj.approved_by_id is not None


class PatientPreferenceSerializer(_Base):
    class Meta(_Base.Meta):
        model = PatientPreference
        read_only_fields = ("id", "patient", "created_at", "updated_at")


class PatientAdmissionSerializer(_Base):
    class Meta(_Base.Meta):
        model = PatientAdmission


class PatientSerializer(serializers.ModelSerializer):
    """allergy_documentation_status / allergy_profile_state are read-only here: they change only through clinician-only endpoints,
    because 'no known allergy' on a VERIFIED profile is what lets a meal reach SAFE."""
    full_name = serializers.SerializerMethodField()
    physician_name = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = "__all__"
        read_only_fields = ("id", "bmi", "record_version", "created_at", "updated_at", "allergy_documentation_status", "allergy_profile_state",
                            "allergy_profile_submitted_by")

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}"

    def get_physician_name(self, obj):
        return (obj.physician.get_full_name() or obj.physician.email) if obj.physician_id else ""


class PatientDietaryProfileSerializer(serializers.ModelSerializer):
    medical_conditions = serializers.SerializerMethodField()
    dietary_restrictions = serializers.SerializerMethodField()
    nutrition_targets = serializers.SerializerMethodField()
    preferences = serializers.SerializerMethodField()
    allergies = serializers.SerializerMethodField()
    therapeutic_diets = serializers.SerializerMethodField()

    class Meta:
        model = Patient
        fields = ("id", "hospital_registration_number", "first_name", "last_name", "date_of_birth", "sex", "height_cm", "weight_kg", "bmi", "ward",
                  "bed_number", "admission_status", "allergy_documentation_status", "allergy_profile_state", "feeding_swallowing_restrictions",
                  "medical_conditions", "dietary_restrictions", "nutrition_targets", "preferences", "allergies", "therapeutic_diets", "record_version")

    def get_medical_conditions(self, obj):
        return PatientMedicalConditionSerializer(obj.medical_conditions.filter(is_active=True), many=True).data

    def get_dietary_restrictions(self, obj):
        return PatientDietaryRestrictionSerializer(obj.dietary_restrictions.filter(is_active=True), many=True).data

    def get_nutrition_targets(self, obj):
        return PatientNutritionTargetSerializer(obj.nutrition_targets.filter(is_active=True), many=True).data

    def get_preferences(self, obj):
        return PatientPreferenceSerializer(obj.preferences.filter(is_active=True), many=True).data

    def get_allergies(self, obj):
        from apps.allergies.serializers import PatientAllergySerializer
        return PatientAllergySerializer(obj.allergies.filter(is_active=True).select_related("ingredient"), many=True).data

    def get_therapeutic_diets(self, obj):
        return [{"id": str(a.id), "diet_id": str(a.diet_id), "code": a.diet.code, "name": a.diet.name, "notes": a.notes}
                for a in obj.therapeutic_diets.filter(is_active=True).select_related("diet")]

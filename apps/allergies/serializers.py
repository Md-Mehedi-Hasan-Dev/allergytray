from rest_framework import serializers

from apps.allergies.models import PatientAllergy, PatientAllergyEvidence


class PatientAllergyEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientAllergyEvidence
        fields = "__all__"
        read_only_fields = ("id", "allergy", "recorded_by", "created_at", "updated_at")


class PatientAllergySerializer(serializers.ModelSerializer):
    """Verification fields are read-only: status can change ONLY through the physician-only verify endpoint."""
    ingredient_name = serializers.CharField(source="ingredient.canonical_name", read_only=True, default=None)
    verified_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PatientAllergy
        fields = "__all__"
        read_only_fields = ("id", "patient", "verification_status", "verified_by", "verified_at", "record_version", "created_at", "updated_at", "normalized_identity")

    def get_verified_by_name(self, obj):
        return (obj.verified_by.get_full_name() or obj.verified_by.email) if obj.verified_by_id else ""

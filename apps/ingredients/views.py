from collections import deque

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CLINICIANS, RoleAccess, user_has_any_role
from apps.audit.services import write_audit
from apps.ingredients.models import (
    Ingredient, IngredientAllergenComponent, IngredientRelationship, IngredientSynonym, IngredientVerificationRecord, VerificationStatus,
)
from apps.ingredients.normalization import normalize_ingredient_text, search_ingredient_matches
from apps.ingredients.serializers import (
    IngredientAllergenComponentSerializer, IngredientNormalizeSerializer, IngredientRelationshipSerializer, IngredientSerializer, IngredientSynonymSerializer,
)

VALIDATORS = ("physician", "dietitian")           # who may mark a link as clinically validated
STRONG = {"contains", "derived_from", "confirmed_allergenic_component", "is_a"}


def _ingredient_detail(ing: Ingredient) -> dict:
    from apps.nutrition.models import IngredientNutrition
    from apps.nutrition.quality import ingredient_values_per_100, quality_problems
    rows = list(IngredientNutrition.objects.filter(ingredient=ing).select_related("nutrient"))
    out = IngredientSerializer(ing).data
    out["relationships_out"] = IngredientRelationshipSerializer(IngredientRelationship.objects.filter(source_ingredient=ing, is_active=True).select_related("source_ingredient", "target_ingredient"), many=True).data
    out["relationships_in"] = IngredientRelationshipSerializer(IngredientRelationship.objects.filter(target_ingredient=ing, is_active=True).select_related("source_ingredient", "target_ingredient"), many=True).data
    out["allergen_components"] = IngredientAllergenComponentSerializer(IngredientAllergenComponent.objects.filter(ingredient=ing).select_related("ingredient", "allergen_ingredient"), many=True).data
    out["nutrition"] = [{"id": str(r.id), "code": r.nutrient.code, "name": r.nutrient.name, "value": float(r.nutrient_value), "unit": r.nutrient.unit,
                         "per": f"{float(r.reference_quantity):g} {r.reference_unit}", "status": r.verification_status} for r in rows]
    out["nutrition_quality_problems"] = quality_problems(ingredient_values_per_100(rows))
    out["children"] = list(Ingredient.objects.filter(parent_ingredient=ing, is_active=True).values_list("canonical_name", flat=True)[:30])
    return out


class IngredientListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = IngredientSerializer
    search_fields = ("canonical_name", "normalized_name", "category", "description", "synonyms__synonym")
    filterset_fields = ("category", "verification_status", "allergen_info_status")

    def get_queryset(self):
        return Ingredient.objects.filter(is_active=True).select_related("parent_ingredient").prefetch_related("synonyms").distinct().order_by("canonical_name")

    def create(self, request, *args, **kwargs):
        name = request.data.get("canonical_name", "")
        matches = search_ingredient_matches(name)
        if matches.matching_method in {"exact_name", "synonym"}:
            raise DomainError(f"'{name}' already exists in the registry as '{matches.matched_canonical_name}'.", code="already_exists",
                              status_code=status.HTTP_409_CONFLICT, details={"already_exists": True, "normalization": matches.to_dict()})
        if matches.candidates and not request.data.get("confirm_new"):
            raise DomainError("Possible duplicates found. Check them, then confirm to register as a new ingredient.", code="confirmation_required",
                              status_code=status.HTTP_409_CONFLICT, details={"requires_confirmation": True, "normalization": matches.to_dict()})
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ingredient = serializer.save()
        write_audit(action="ingredient.register", entity_type="ingredient", entity_id=ingredient.id, request=request,
                    details={"canonical_name": ingredient.canonical_name, "confirmed_new_despite_candidates": bool(matches.candidates)})
        return success_response(IngredientSerializer(ingredient).data, status_code=status.HTTP_201_CREATED)


class IngredientSearchView(views.APIView):
    def get(self, request):
        return success_response(search_ingredient_matches(request.query_params.get("q", "")).to_dict())


class IngredientNormalizeView(views.APIView):
    def post(self, request):
        serializer = IngredientNormalizeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return success_response(search_ingredient_matches(serializer.validated_data["name"]).to_dict())


class IngredientDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    queryset = Ingredient.objects.all()
    serializer_class = IngredientSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def retrieve(self, request, *args, **kwargs):
        return success_response(_ingredient_detail(self.get_object()))

    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        ing = self.get_object()
        serializer = self.get_serializer(ing, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_name = serializer.validated_data.get("canonical_name")
        if new_name:
            clash = Ingredient.objects.filter(normalized_name=normalize_ingredient_text(new_name)).exclude(pk=ing.pk).first()
            if clash:
                raise DomainError(f"Another ingredient is already called '{clash.canonical_name}'.", code="already_exists", status_code=409)
        info = request.data.get("allergen_info_status")
        if info is not None:
            if info not in {"unknown", "declared", "documented_none"}:
                raise DomainError("allergen_info_status must be unknown, declared or documented_none")
            if info == "documented_none" and (IngredientAllergenComponent.objects.filter(ingredient=ing).exists()
                                              or IngredientRelationship.objects.filter(source_ingredient=ing, is_active=True).exists()):
                raise DomainError("This ingredient has recorded components or relationships, so it cannot be documented as having none.")
            ing.allergen_info_status = info
            ing.save(update_fields=["allergen_info_status", "updated_at"])
        material = {"parent_ingredient", "canonical_name", "category"} & set(serializer.validated_data)
        extra = {}
        if ing.verification_status == VerificationStatus.VERIFIED and material:
            extra["verification_status"] = VerificationStatus.UNVERIFIED     # a material change must be re-verified
        ing = serializer.save(**extra)
        write_audit(action="ingredient.update", entity_type="ingredient", entity_id=ing.id, request=request,
                    details={"fields": list(request.data.keys()), "verification_reset": bool(extra)})
        return success_response(_ingredient_detail(ing))


class IngredientVerifyView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = VALIDATORS

    @transaction.atomic
    def post(self, request, pk):
        from apps.nutrition.models import IngredientNutrition
        from apps.nutrition.quality import ingredient_values_per_100, quality_problems
        ingredient = get_object_or_404(Ingredient.objects.select_for_update(), pk=pk)
        problems = quality_problems(ingredient_values_per_100(IngredientNutrition.objects.filter(ingredient=ingredient).select_related("nutrient")))
        if problems:
            raise DomainError("Nutrition data have quality problems and cannot be verified: " + "; ".join(problems), code="quality_problem")
        if ingredient.allergen_info_status == "unknown":
            raise DomainError("Document the allergen information first: record its allergenic components, or mark it as 'documented none'.", code="allergen_info_missing")
        previous = ingredient.verification_status
        ingredient.verification_status = VerificationStatus.VERIFIED
        ingredient.bump_version()
        ingredient.save()
        IngredientVerificationRecord.objects.create(ingredient=ingredient, previous_status=previous, new_status=ingredient.verification_status,
                                                    verified_by=request.user, notes=request.data.get("notes", ""))
        write_audit(action="ingredient.verify", entity_type="ingredient", entity_id=ingredient.id, request=request)
        return success_response(IngredientSerializer(ingredient).data)


class IngredientGraphView(views.APIView):
    """What does this ingredient lead to? Runs the same closure the verification engine uses."""

    def get(self, request, pk):
        from apps.verification.services import load_graph
        from verification_service.engine.graph import compute_exposure, describe_path, edges_from_payload
        ing = get_object_or_404(Ingredient, pk=pk)
        graph = load_graph([ing.id])
        exposure = compute_exposure([str(ing.id)], edges_from_payload(graph["relationships"], graph["components"]), graph["names"])
        c = exposure.closures[str(ing.id)]
        reach = [{"id": k, "name": exposure.name(k), "strength": r.strength, "depth": r.depth, "path": describe_path(exposure, str(ing.id), r.path)}
                 for k, r in sorted(c.reach.items(), key=lambda kv: (kv[1].strength != "definitive", kv[1].depth))]
        return success_response({"ingredient": {"id": str(ing.id), "name": ing.canonical_name}, "reaches": reach,
                                 "cycles": [[exposure.name(n) for n in cyc] for cyc in c.cycles], "truncated": c.truncated})


class IngredientSynonymCreateView(generics.CreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = IngredientSynonymSerializer

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        norm = normalize_ingredient_text(ser.validated_data["synonym"])
        ing = ser.validated_data["ingredient"]
        clash = Ingredient.objects.filter(normalized_name=norm).exclude(pk=ing.pk).first()
        clash_syn = IngredientSynonym.objects.filter(normalized_synonym=norm, is_active=True).exclude(ingredient=ing).first()
        if clash or clash_syn:
            other = clash.canonical_name if clash else clash_syn.ingredient.canonical_name
            raise DomainError(f"'{ser.validated_data['synonym']}' already refers to '{other}'. A name must never point to two ingredients.", code="ambiguous_synonym", status_code=409)
        obj = ser.save(normalized_synonym=norm)
        write_audit(action="ingredient.synonym", entity_type="ingredient", entity_id=ing.id, request=request, details={"synonym": obj.synonym})
        return success_response(IngredientSynonymSerializer(obj).data, status_code=201)


def _reaches(start_id, goal_id) -> bool:
    seen, queue = {start_id}, deque([start_id])
    while queue:
        node = queue.popleft()
        if node == goal_id:
            return True
        for t in IngredientRelationship.objects.filter(source_ingredient_id=node, is_active=True).values_list("target_ingredient_id", flat=True):
            if t not in seen:
                seen.add(t)
                queue.append(t)
    return False


class IngredientRelationshipListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = IngredientRelationshipSerializer
    filterset_fields = ("source_ingredient", "target_ingredient", "relationship_type", "is_clinically_validated")
    search_fields = ("source_ingredient__canonical_name", "target_ingredient__canonical_name")

    def get_queryset(self):
        return IngredientRelationship.objects.filter(is_active=True).select_related("source_ingredient", "target_ingredient").order_by("-created_at")

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        src, dst = ser.validated_data["source_ingredient"], ser.validated_data["target_ingredient"]
        rtype = ser.validated_data["relationship_type"]
        if src.pk == dst.pk:
            raise DomainError("An ingredient cannot be related to itself.")
        if _reaches(dst.pk, src.pk):
            raise DomainError(f"This link would create a cycle ({dst.canonical_name} already leads back to {src.canonical_name}).", code="cycle")
        if IngredientRelationship.objects.filter(source_ingredient=src, target_ingredient=dst, relationship_type=rtype).exists():
            raise DomainError("This relationship already exists.", code="already_exists", status_code=409)
        want_valid = bool(request.data.get("is_clinically_validated"))
        if want_valid and not user_has_any_role(request.user, VALIDATORS):
            raise DomainError("Only a physician or dietitian can mark a relationship as clinically validated.", status_code=403, code="forbidden")
        definitive = want_valid and bool(request.data.get("creates_definitive_allergy_conflict")) and rtype in STRONG
        obj = ser.save(is_clinically_validated=want_valid, approved_by=request.user if want_valid else None, creates_definitive_allergy_conflict=definitive)
        write_audit(action="ingredient.relationship.create", entity_type="ingredient_relationship", entity_id=obj.id, request=request, details={"validated": want_valid, "type": rtype})
        return success_response(IngredientRelationshipSerializer(obj).data, status_code=201)


class IngredientRelationshipDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [RoleAccess]
    write_roles = VALIDATORS
    queryset = IngredientRelationship.objects.select_related("source_ingredient", "target_ingredient")
    serializer_class = IngredientRelationshipSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def patch(self, request, *a, **k):
        rel = self.get_object()
        if "is_clinically_validated" in request.data:
            rel.is_clinically_validated = bool(request.data["is_clinically_validated"])
            rel.approved_by = request.user if rel.is_clinically_validated else None
        if "creates_definitive_allergy_conflict" in request.data:
            rel.creates_definitive_allergy_conflict = bool(request.data["creates_definitive_allergy_conflict"]) and rel.relationship_type in STRONG
        if "provenance" in request.data:
            rel.provenance = request.data["provenance"]
        rel.bump_version()
        rel.save()
        write_audit(action="ingredient.relationship.update", entity_type="ingredient_relationship", entity_id=rel.id, request=request, details={"validated": rel.is_clinically_validated})
        return success_response(IngredientRelationshipSerializer(rel).data)

    def delete(self, request, *a, **k):
        rel = self.get_object()
        rel.is_active = False
        rel.save(update_fields=["is_active", "updated_at"])
        write_audit(action="ingredient.relationship.deactivate", entity_type="ingredient_relationship", entity_id=rel.id, request=request)
        return success_response({"deactivated": True})


class AllergenComponentListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = IngredientAllergenComponentSerializer
    filterset_fields = ("ingredient", "allergen_ingredient")

    def get_queryset(self):
        return IngredientAllergenComponent.objects.select_related("ingredient", "allergen_ingredient").order_by("-created_at")

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        confirmed = bool(request.data.get("is_confirmed")) and user_has_any_role(request.user, VALIDATORS)
        if request.data.get("is_confirmed") and not confirmed:
            raise DomainError("Only a physician or dietitian can confirm an allergenic component.", status_code=403, code="forbidden")
        obj = ser.save(is_confirmed=confirmed, verified_by=request.user if confirmed else None)
        if obj.ingredient.allergen_info_status != "declared":
            obj.ingredient.allergen_info_status = "declared"
            obj.ingredient.save(update_fields=["allergen_info_status", "updated_at"])
        write_audit(action="ingredient.component.create", entity_type="ingredient_allergen_component", entity_id=obj.id, request=request, details={"confirmed": confirmed})
        return success_response(IngredientAllergenComponentSerializer(obj).data, status_code=201)

from django.conf import settings


def hospital_context(request):
    return {
        "HOSPITAL_NAME": getattr(settings, "HOSPITAL_NAME", "Hospital"),
    }

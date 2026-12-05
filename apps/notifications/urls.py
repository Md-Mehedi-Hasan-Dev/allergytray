from django.urls import path
from rest_framework import generics
from rest_framework.serializers import ModelSerializer

from apps.accounts.exceptions import success_response
from apps.notifications.models import Notification


class NotificationSerializer(ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)


urlpatterns = [
    path("notifications/", NotificationListView.as_view()),
]

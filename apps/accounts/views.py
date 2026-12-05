from django.contrib.auth import login, logout
from rest_framework import generics, permissions, status, views
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.exceptions import success_response
from apps.accounts.models import User
from apps.accounts.serializers import LoginSerializer, UserSerializer


class LoginView(views.APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        login(request, user, backend="apps.accounts.backends.EmailBackend")
        refresh = RefreshToken.for_user(user)
        return success_response(
            {
                "user": UserSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            message="logged_in",
        )


class LogoutView(views.APIView):
    def post(self, request):
        logout(request)
        return success_response(message="logged_out")


class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        return success_response(UserSerializer(request.user).data)


class RefreshView(TokenRefreshView):
    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        return success_response(response.data, status_code=response.status_code)


class UserListView(generics.ListAPIView):
    queryset = User.objects.all().select_related("department")
    serializer_class = UserSerializer
    search_fields = ("email", "first_name", "last_name", "employee_id")

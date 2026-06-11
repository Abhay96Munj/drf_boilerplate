from core.base_classes import BaseModelViewSet
from .models import Otp, Roles, State, User, Address, Country
from django.utils import timezone
from django.shortcuts import redirect
from .serializers import (
    UserSerializer,
    RoleSerializer,
    CountryStateSerializer,
    ProfileSerializer,
    StateSerializer,
    AddressSerializer
)
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView
from rest_framework.response import Response
from django.views.generic import TemplateView
from rest_framework import generics, mixins
from rest_framework import status, permissions
from rest_framework.generics import ListAPIView
from rest_framework.views import exception_handler
from django.contrib.auth import authenticate, logout
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework.permissions import AllowAny
from datetime import timedelta
from django.contrib.auth.hashers import make_password
from django.utils.timezone import now
from random import randint
from accounts.utils import send_user_email
import random
import datetime
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
from io import StringIO
import base64
import csv
from django.contrib.auth.hashers import check_password
# import boto3
from django.conf import settings
from .utils import SignupEmailSender, validate_password, ForgotPasswordEmailSender
from django.core.exceptions import ValidationError




# from store.logs import log_user_action
import logging

logger = logging.getLogger("project_name")


def custom_exception_handler(exc, context):
    """this function is called when an exception and generated define schema of
    exception response for simplicity. it only took first exception and first message

    Args:
        exc (Exception): generated exception

    Returns:
        json: custom response data
    """

    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        for field, errors in response.data.items():
            if isinstance(errors, list):
                response.data = {
                    "status": False,
                    "status_code": response.status_code,
                    "message": errors[0],  # Use the first error message
                    "error_field": field,
                }
                break
    return response


class CustomTokenRefreshView(TokenRefreshView):
    """
    Handles refresh Token and updates the user's last login .

    Args:
        request: The HTTP request object.

    Returns:
        Response: In response it contains the new access and refresh tokens, or an error message if an exception occurs.
    """

    def post(self, request, *args, **kwargs):
        # Call the original refresh method
        response = super().post(request, *args, **kwargs)

        # Update last_login field
        try:
            access_token = response.data.get("access")
            if access_token:
                # Decode the token to get the user
                token = AccessToken(access_token)
                user_id = token["user_id"]

                # Get the user instance and update the last_login
                user_instance = User.objects.get(id=user_id)
                user_instance.last_login = timezone.now()
                user_instance.save(update_fields=["last_login"])
        except Exception as e:
            return Response(
                {"detail": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return response


"""
Admin Login
"""


class AdminLoginView(TemplateView):
    """
    Redirects to admin web login page.
    """

    def get(self, request, *args, **kwargs):
        return redirect("accounts:web_login")


class AdminUserViewSet(BaseModelViewSet):
    """
    Manages admin user operations.
    """

    queryset = User.objects.all().order_by("-created_at")
    serializer_class = ProfileSerializer

"""
SignUp Api
"""


class SignupApiView(APIView):
    """
    Handles user registration and OTP generation.
    """

    permission_classes = (AllowAny,)

    def post(self, request, *args, **kwargs):
        """
        Processes user signup and sends OTP.
        """

        if not request.data.get("first_name"):
            return Response(
                {"message": "Please enter first name", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not request.data.get("last_name"):
            return Response(
                {"message": "Please enter last name", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # if not request.data.get("country_name"):
        #     return Response(
        #         {"message": "Please Provide a Country Name", "status": False},
        #         status=status.HTTP_400_BAD_REQUEST,
        #     )
        # if not request.data.get("country_id"):
        #     return Response(
        #         {"message": "Please Provide a Country id", "status": False},
        #         status=status.HTTP_400_BAD_REQUEST,
            # )
        if not request.data.get("email"):
            return Response(
                {"message": "Please enter email", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not request.data.get("password"):
            return Response(
                {"message": "Please enter password", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = UserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        
        
        logger.info(f"User {user.email} signed up successfully. User ID: {user.id}")        
        return Response(
            {
                "status": True,
                "status_code": status.HTTP_201_CREATED,
                "message": "User created successfully. OTP sent to email.",
                "data": serializer.data,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginApiView(APIView):
    """
    This LoginApiView class handles user login.

    Only Admin users can log in. The API validates credentials,
    checks account status, and returns tokens upon successful login.
    Methods:
        post(request): Handles admin login.
    """

    permission_classes = (permissions.AllowAny,)

    def post(self, request, *args, **kwargs):
        
        user_agent = request.headers.get("User-Agent")
        if not request.data.get("email"):
            return Response(
                {"message": "Please enter email", "status": status.HTTP_400_BAD_REQUEST}
            )
        if not request.data.get("password"):
            return Response(
                {"message": "Please enter password"}, status=status.HTTP_400_BAD_REQUEST
            )

        email = request.data.get("email")
        password = request.data.get("password")        

       
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {"message": "We couldn't find an account with that email. Please sign up.", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Authenticate
        user_auth = authenticate(username=email, password=password)
        if not user_auth:
            user.failed_login_attempts += 1
            user.save(update_fields=["failed_login_attempts"])
            remaining = 4 - user.failed_login_attempts
            
            if remaining <= 0:
                return Response(
                    {
                        "message": "Too many login attempts. Please use 'Forgot Password' to reset your password.",
                        "status": False,
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

            return Response(
                {
                    "message": f"Invalid credentials. {remaining} attempts left.",
                    "status": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Reset failed attempts on successful login
        user.failed_login_attempts = 0
        user.last_login = timezone.now()
        user.save(update_fields=["failed_login_attempts", "last_login"])

       
        if not user.is_active:
            otp = Otp.objects.filter(user=user).first()
            if not otp.is_active:
                otp_code = str(random.randint(100000, 999999))  # 6-digit OTP
                otp.otp = otp_code
                otp.otp_expire = datetime.datetime.now() + datetime.timedelta(
                    minutes=30
                )
                send_user_email(user)
                return Response(
                    {
                        "message": "Your email is not verified. Please verify your email or contact admin.",
                        "status": status.HTTP_400_BAD_REQUEST,
                        "is_verified": False,
                    }
                )
            return Response(
                {
                    "message": "Your account has been deactivated. Please contact admin to activate your account.",
                    "status": status.HTTP_400_BAD_REQUEST,
                }
            )

        logger.info(f"User {user.email} logged in successfully. User ID: {user.id}")

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)

        data = UserSerializer(user, context={"request": request}).data
        data.update(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
            }
        )

        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "Logged In Successfully",
                "data": data,
            },
            status=status.HTTP_200_OK,
        )

class LogOutView(APIView):
    """
    This LogOutView class handles user logout.

    Allows authenticated users to log out by invalidating their refresh token,
    clearing the session, and updating the last login timestamp.

    Methods:
        post(request): Handles user logout.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            user = request.user
            logger.info(
                f"User {user.email} logged out successfully. User ID: {user.id}"
            )
            user.last_login = timezone.now()
            user.save(update_fields=["last_login"])
            refresh_token = request.data.get("refresh_token")
            token = RefreshToken(refresh_token)
            token.blacklist()
            logout(request)
            request.session.flush()

            return Response(
                {
                    "status": True,
                    "status_code": status.HTTP_205_RESET_CONTENT,
                    "message": "Logged out Successfully",
                },
                status=status.HTTP_205_RESET_CONTENT,
            )
        except Exception as e:
            return Response(
                {
                    "status": "error",
                    "status_code": status.HTTP_400_BAD_REQUEST,
                    "message": "Bad request",
                    "error": str(e),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class TestingResponse(APIView):
    """
    Tests authentication for users. Returns test response for authenticated users.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        print("request.user", request.user.role)
        return Response({"message": "Hello World"}, status=status.HTTP_200_OK)


class RoleView(ListAPIView):
    """
    Lists all available user roles.
    """

    serializer_class = RoleSerializer
    queryset = Roles.objects.all()


class VerifyOtpView(APIView):
    """
    This VerifyOtpView class handles OTP verification.

    Users can verify their OTP for login or registration. The API validates the
    provided email and OTP, checks for expiry, and activates the user account
    upon successful verification.

    Methods:
        post(request): Handles OTP verification.
    """

    permission_classes = (permissions.AllowAny,)

    def post(self, request, *args, **kwargs):
        user_email = request.data.get("email")
        otp_sent = request.data.get("otp")

        if not user_email or not otp_sent:
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_400_BAD_REQUEST,
                    "message": "Please provide both email and OTP.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email=user_email).first()
        if not user:
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_404_NOT_FOUND,
                    "message": "Invalid User email provided! Please provide a correct email.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        otp_obj = Otp.objects.filter(user=user, otp=otp_sent).first()
        if not otp_obj:
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_404_NOT_FOUND,
                    "message": "Invalid OTP provided!",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # Check if OTP is expired
        if timezone.now() > otp_obj.created_at + timedelta(minutes=30):
            otp_obj.delete()
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_400_BAD_REQUEST,
                    "message": "OTP has expired. Please Regenerate Again!",
                    "is_verified": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # OTP is valid
        otp_obj.is_active = True
        otp_obj.save()

        user.is_active = True
        user.save()

        serializer = UserSerializer(user)

        logger.info(f"User {user.email} verified successfully. User ID: {user.id}")

        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "User verified successfully.",
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordRequestOtpView(APIView):
    """
    Handle POST request to generate and send OTP for password reset.

    This method generates a one-time password (OTP) for a user who has forgotten
    their password. It creates or updates an OTP entry in the database and sends
    the OTP to the user's email.

    Parameters:
    - request (HttpRequest): The HTTP request object.
    - *args: Variable length argument list.
    - **kwargs: Arbitrary keyword arguments.

    Returns:
    - Response: A Django Rest Framework Response object containing:
        - status (bool): Indicates whether the operation was successful.
        - message (str): A descriptive message about the result of the operation.
        - HTTP status code:
            - 200 OK if OTP was successfully sent
            - 400 BAD REQUEST if email is not provided
            - 404 NOT FOUND if user with provided email does not exist
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        email = request.data.get("email")
        if not email:
            return Response(
                {"status": False, "message": "Email is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(email=email).first()
        if not user:
            return Response(
                {"status": False, "message": "User with this email does not exist.","status_code": status.HTTP_404_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Generate OTP
        otp_code = str(randint(100000, 999999))
        otp_expire_time = now() + timedelta(minutes=30)

        # Create or update OTP entry
        otp_obj, created = Otp.objects.update_or_create(
            user=user,
            defaults={
                "otp": otp_code,
                "otp_expire": otp_expire_time,
                "is_active": True,
            },
        )
        if otp_obj:
            forgot_password_email_sender = ForgotPasswordEmailSender(user, otp_obj.otp)
            email_sent = forgot_password_email_sender.send_email()
            logger.info(f"User Otp Sent on mail : {user.email}")
        else:
            logger.info("User signed up successfully but OTP not found")

        # send_user_email(user)

        return Response(
            {"status": True, 
             "message": "OTP has been sent to your email.",
             "status_code": status.HTTP_200_OK},
            status=status.HTTP_200_OK,
        )


class ForgotPasswordVerifyOtpView(APIView):
    """
    Verifies OTP and resets user password.
    """

    permission_classes = [permissions.AllowAny]
    def post(self, request, *args, **kwargs):
        logger.info("ForgotPasswordVerifyOtpView called with data: %s", request.data)
        email = request.data.get("email")
        otp_code = request.data.get("otp")
        new_password = request.data.get("new_password")
        try:
            validate_password(new_password)
        except ValidationError as e:
            return Response(
                {
                    "status": False,
                    "message": str(e),
                    "status_code": status.HTTP_400_BAD_REQUEST,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not email or not otp_code or not new_password:
            return Response(
                {
                    "status": False,
                    "message": "Email, OTP, and new password are required.",
                    "status_code": status.HTTP_400_BAD_REQUEST,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Fetch user by email
        user = User.objects.filter(email=email).first()
        if not user:
            return Response(
                {"status": False, 
                 "message": "User with this email does not exist.",
                 "status_code": status.HTTP_404_NOT_FOUND
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # Fetch OTP entry for the user
        otp_entry = Otp.objects.filter(user=user, otp=otp_code).first()

        if not otp_entry:
            return Response(
                {"status": False, 
                 "message": "Invalid OTP.",
                 "status_code": status.HTTP_400_BAD_REQUEST},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if OTP has expired
        if otp_entry.otp_expire < timezone.now():
            otp_entry.is_active = False
            otp_entry.save()  # Deactivate expired OTP
            return Response(
                {
                    "status": False, 
                    "is_verify": False, 
                    "message": "OTP has expired.",
                    "status_code": status.HTTP_400_BAD_REQUEST
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # OTP is valid, update the password and reset login attempts
        user.password = make_password(new_password)
        user.failed_login_attempts = 0
        user.save(update_fields=["password", "failed_login_attempts"])

        # Deactivate the OTP entry after successful password reset
        otp_entry.is_active = False
        otp_entry.save(update_fields=["is_active"])

        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "Password has been reset successfully.",
            },
            status=status.HTTP_200_OK,
        )


class Country_State_List(
    generics.GenericAPIView, mixins.ListModelMixin, mixins.RetrieveModelMixin
):
    """
    A view for retrieving a list of countries and their associated states.

    This view provides functionality to either list all countries and their states
    or retrieve a specific country by its ID. It uses the CountryStateSerializer
    for data serialization and doesn't apply pagination to the results.

    Attributes:
        serializer_class (Serializer): The serializer class for country and state data.
        queryset (QuerySet): The base queryset for retrieving countries, including related states.
        pagination_class (None): Pagination is disabled for this view.
    """

    serializer_class = CountryStateSerializer
    queryset = Country.objects.prefetch_related("states").all()
    pagination_class = None
    permission_classes = [permissions.AllowAny]

    @swagger_auto_schema(
        operation_description="Get a list of countries and their states, or retrieve a specific country by its ID.",
        responses={
            200: openapi.Response(
                description="Country and state list retrieved successfully",
                schema=CountryStateSerializer(many=True),
            ),
            400: openapi.Response(
                description="Bad request, invalid input parameters or failed retrieval"
            ),
        },
    )
    def get(self, request, *args, **kwargs):
        if kwargs.get("pk"):
            response = self.retrieve(request, *args, **kwargs)
        response = self.list(request, *args, **kwargs)
        return Response(
            {
                "status": True,
                "status_code": response.status_code,
                "message": "Country fetched successfully",
                "data": response.data,
            },
            status=response.status_code,
        )


class State_List(
    generics.GenericAPIView, mixins.ListModelMixin, mixins.RetrieveModelMixin
):
    """
    A view for retrieving a list of states or a specific state.

    This view provides functionality to either list all states, states for a specific country,
    or retrieve a specific state by its ID. It uses the StateSerializer for data serialization
    and doesn't apply pagination to the results.

    Attributes:
        serializer_class (Serializer): The serializer class for state data.
        pagination_class (None): Pagination is disabled for this view.
    """

    serializer_class = StateSerializer
    pagination_class = None

    def get_queryset(self):
        """
        Get the list of items for this view.

        If a country_id is provided in the request's GET parameters, it returns
        states filtered by that country. Otherwise, it returns all states.

        Returns:
            QuerySet: A queryset of State objects, filtered by country if specified.
        """
        country_id = self.request.GET.get("country_id")
        print("country_id", country_id)
        if country_id:
            return State.objects.filter(country=country_id)
        return State.objects.all()

    @swagger_auto_schema(
        operation_description="Get a list of states for a specific country, or all states if no country is provided.",
        manual_parameters=[
            openapi.Parameter(
                "country_id",
                openapi.IN_QUERY,
                description="ID of the country to filter states",
                type=openapi.TYPE_INTEGER,
            )
        ],
        responses={
            200: openapi.Response(
                description="List of states successfully retrieved",
                schema=StateSerializer(many=True),
            ),
            400: openapi.Response(description="Bad request, invalid parameters"),
        },
    )
    def get(self, request, *args, **kwargs):
        """
        Handle GET requests to retrieve state(s).

        This method either retrieves a list of all states, states for a specific country,
        or a single state if a primary key (pk) is provided in the URL.

        Args:
            request (HttpRequest): The request object.
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments. May contain 'pk' for retrieving a specific state.

        Returns:
            Response: A response object with the following structure:
                {
                    "status": True,
                    "status_code": <HTTP_STATUS_CODE>,
                    "message": "State fetched successfully",
                    "data": <SERIALIZED_STATE_DATA>
                }
        """
        if kwargs.get("pk"):
            response = self.retrieve(request, *args, **kwargs)
        response = self.list(request, *args, **kwargs)
        return Response(
            {
                "status": True,
                "status_code": response.status_code,
                "message": "State fetched successfully",
                "data": response.data,
            },
            status=response.status_code,
        )


class ProfileViewSet(generics.RetrieveUpdateAPIView):
    """
    API endpoint for viewing and editing user profiles.
    """

    queryset = User.objects.all()
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        """
        Retrieve the authenticated user's profile.

        Returns:
            User: The currently authenticated user object.
        """

        return self.request.user

    @swagger_auto_schema(
        operation_description="Update the authenticated user's profile.",
        responses={
            200: openapi.Response(
                description="User profile updated successfully",
                schema=ProfileSerializer,
            ),
            400: openapi.Response(description="Bad request, invalid data."),
            401: openapi.Response(
                description="Authentication credentials were not provided."
            ),
        },
    )
    def update(self, request, *args, **kwargs):
        """
        Update the authenticated user's profile.

        This method overrides the default update behavior to provide a custom response format.

        Args:
            request (HttpRequest): The HTTP request object.
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments.

        Returns:
            Response: A custom response object containing the updated profile data,
                      along with status information and a success message.
        """

        response = super().update(request, *args, **kwargs)
        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "Profile updated successfully",
                "data": response.data,
            },
            status=status.HTTP_200_OK,
        )

    @swagger_auto_schema(
        operation_description="Retrieve the authenticated user's profile.",
        responses={
            200: openapi.Response(
                description="User profile retrieved successfully",
                schema=ProfileSerializer,
            ),
            401: openapi.Response(
                description="Authentication credentials were not provided."
            ),
        },
    )
    def retrieve(self, request, *args, **kwargs):
        """
        Retrieve the authenticated user's profile.

        This method overrides the default retrieve behavior to provide a custom response format.

        Args:
            request (HttpRequest): The HTTP request object.
            *args: Variable length argument list.
            **kwargs: Arbitrary keyword arguments.

        Returns:
            Response: A custom response object containing the user's profile data,
                      along with status information and a success message.
        """

        response = super().retrieve(request, *args, **kwargs)
        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "Profile fetched successfully",
                "data": response.data,
            },
            status=status.HTTP_200_OK,
        )

    @swagger_auto_schema(
        operation_description="Delete the authenticated user's profile picture.",
        responses={
            200: openapi.Response(description="Profile picture deleted successfully."),
            404: openapi.Response(description="No profile picture found to delete."),
            500: openapi.Response(
                description="Internal server error, something went wrong."
            ),
        },
    )
    def delete(self, request):
        user = request.user
        if not user.profile_pic:
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_404_NOT_FOUND,
                    "message": "No profile picture found to delete.",
                    "data": [],
                },
                status=404,
            )

        try:
            key = user.profile_pic.name
            user.profile_pic.delete(save=False)
            user.profile_pic = None
            user.save()
            # try:
            #     s3_client = boto3.client("s3")
            #     s3_client.delete_object(
            #         Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key
            #     )
            #     print("Profile picture deleted from S3 successfully.")
            # except Exception as e:
            #     print(str(e))
            return Response(
                {
                    "status": True,
                    "status_code": status.HTTP_200_OK,
                    "message": "Profile picture deleted successfully.",
                    "data": [],
                },
                status=200,
            )
        except Exception:
            return Response(
                {
                    "status": False,
                    "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "message": "Something went wrong.",
                    "data": [],
                },
                status=500,
            )


class AddressViewSet(BaseModelViewSet):
    """
    Manages CRUD operations for user addresses.
    """

    queryset = Address.objects.all().order_by("-created_at")
    serializer_class = AddressSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None


class ChangePasswordApiView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    """
    API endpoint to change user password.

    Users need to provide their email, old password, and new password.
    The old password is validated before updating to the new password.

    Methods:
        post(request): Handles password change.
    """

    def post(self, request, *args, **kwargs):
        email = request.user.email
        old_password = request.data.get("old_password")
        new_password = request.data.get("new_password")

        if not email:
            return Response(
                {"message": "Please enter email", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not old_password:
            return Response(
                {"message": "Please enter old password", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not new_password:
            return Response(
                {"message": "Please enter new password", "status": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {"message": "User not found.",
                 "status": False,
                 "status_code": status.HTTP_404_NOT_FOUND},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not check_password(old_password, user.password):
            return Response(
                {
                    "message": "Invalid old password.",
                    "status": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save()

        return Response(
            {
                "status": True,
                "status_code": status.HTTP_200_OK,
                "message": "Password changed successfully.",
            },
            status=status.HTTP_200_OK,
        )

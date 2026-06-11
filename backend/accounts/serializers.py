import random
import os
import datetime
import logging
from rest_framework.serializers import ModelSerializer
from rest_framework import serializers
from django.contrib.auth.hashers import make_password
from .models import User, Roles, Address, Otp, Country, State
from django.utils import timezone
from .utils import SignupEmailSender, validate_password

logger = logging.getLogger("project_name")


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Roles
        fields = ["name"]


class OtpSerializer(serializers.ModelSerializer):
    class Meta:
        model = Otp
        fields = ["is_active"]


class CountrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Country
        fields = ["id", "name", "code"]


class StateSerializer(serializers.ModelSerializer):
    class Meta:
        model = State
        fields = ["id", "name", "country"]


class CountryStateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Country
        fields = [
            "id",
            "name",
            "code",
        ]


class AddressSerializer(serializers.ModelSerializer):
    country = serializers.PrimaryKeyRelatedField(queryset=Country.objects.all())
    state = serializers.PrimaryKeyRelatedField(queryset=State.objects.all())

    class Meta:
        model = Address
        fields = [
            "id",
            "address_1",
            "address_2",
            "city",
            "pincode",
            "address_type",
            "country",
            "state",
        ]


class ProfileSerializer(ModelSerializer):
    current_password = serializers.CharField(write_only=True)
    role = RoleSerializer(read_only=True)
    profile_pic = serializers.SerializerMethodField()
    _profile_pic_file = serializers.FileField(
        source="profile_pic", write_only=True, required=False, allow_null=True
    )

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "username",
            "email",
            "mobile_code",
            "mobile_no",
            "gender",
            "profile_pic",
            "_profile_pic_file",
            "password",
            "current_password",
            "last_login",
            "role",
            "is_active",
        ]
        extra_kwargs = {
            "password": {"write_only": True, "required": False},
        }

    def get_profile_pic(self, obj):
        if not obj.profile_pic:
            return None
        from core.base_classes import get_asset_url
        return get_asset_url(obj.profile_pic.name, is_protected=False)

    def update(self, instance, validated_data):
        if "profile_pic" in validated_data:
            self.delete_old_profile_pic(instance)

        for attr, value in validated_data.items():
            if attr == "password":
                instance.password = make_password(value)
            else:
                setattr(instance, attr, value)

        if validated_data.get("password"):
            current_password = validated_data.get("current_password")
            if not current_password:
                raise serializers.ValidationError(
                    {"password": ["Current password is required."]}
                )
            if not instance.check_password(current_password):
                raise serializers.ValidationError(
                    {"password": ["Current password is incorrect."]}
                )
            if current_password == validated_data["password"]:
                raise serializers.ValidationError(
                    {
                        "password": [
                            "New password should be different from the current password."
                        ]
                    }
                )
            instance.password = make_password(validated_data["password"])

        instance.save()
        return instance

    def delete_old_profile_pic(self, instance):
        """
        Deletes the old profile picture if it exists and a new one is uploaded.
        """
        if instance.profile_pic:
            try:
                old_pic_path = instance.profile_pic.path
                if os.path.isfile(old_pic_path):
                    os.remove(old_pic_path)
            except Exception as e:
                print(f"Error deleting old profile picture: {e}")


class UserSerializer(ModelSerializer):
    role = RoleSerializer(read_only=True)
    otp = OtpSerializer(read_only=True)
    profile_pic = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "mobile_code",
            "mobile_no",
            "gender",
            "profile_pic",
            "password",
            "is_active",
            "last_login",
            "role",
            "otp",
        ]
        extra_kwargs = {"password": {"write_only": True}}

    def get_profile_pic(self, obj):
        if not obj.profile_pic:
            return None
        from core.base_classes import get_asset_url
        return get_asset_url(obj.profile_pic.name, is_protected=False)

    def validate_password(self, password):
        return validate_password(password)

    def create(self, validated_data):
        validated_data.pop("role", None)
        validated_data["password"] = make_password(validated_data["password"])
        validated_data["is_active"] = False
        user = User.objects.create(**validated_data)
        otp_code = str(random.randint(100000, 999999))
        otp_obj = Otp.objects.create(
            otp=otp_code,
            # otp="123456",
            is_active=False,
            user=user,
            otp_expire=timezone.now() + datetime.timedelta(minutes=30),
        )
        if otp_obj:
            signup_email_sender = SignupEmailSender(user, otp_obj.otp)
            email_sent = signup_email_sender.send_email()
            logger.info(f"User request Otp again on mail : {user.email}")
        else:
            logger.info("User signed up successfully but OTP not found")
        return user

    def validate_role(self, value):
        current_user = self.context["request"].user
        if value.name.lower() == "admin" and not (
            current_user.is_superuser or current_user.role.name == "admin"
        ):
            raise serializers.ValidationError(
                "Only admins or superusers can assign the admin role."
            )
        return value

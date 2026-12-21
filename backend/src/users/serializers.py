from rest_framework import serializers

from .models import User


class AccountSerializer(serializers.ModelSerializer):
    has_password = serializers.SerializerMethodField()

    def get_has_password(self, user) -> bool:
        return bool(user.password)

    class Meta:
        model = User
        fields = [
            "id",
            "public_id",
            "email",
            "is_guest",
            "has_password",
            "full_name",
            "organization",
            "role",
            "tier",
            "preferred_home",
            "created_at",
            "last_seen_at",
        ]
        read_only_fields = [
            "id",
            "public_id",
            "email",
            "is_guest",
            "tier",
            "created_at",
            "last_seen_at",
        ]

    def validate_full_name(self, value):
        return value.strip()

    def validate_organization(self, value):
        return value.strip()

    def validate_role(self, value):
        return value.strip()

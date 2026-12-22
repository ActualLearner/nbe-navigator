from rest_framework import serializers

from .models import User


class AccountSerializer(serializers.ModelSerializer):
    has_password = serializers.SerializerMethodField()
    answers = serializers.SerializerMethodField()

    def get_has_password(self, user) -> bool:
        return bool(user.password)

    def get_answers(self, user) -> dict | None:
        """Today's answer allowance: limit, remaining and reset time."""
        from chat.services.rate_limits import daily_allowance

        allowance = daily_allowance(user)
        return allowance.as_dict() if allowance else None

    class Meta:
        model = User
        fields = [
            "id",
            "public_id",
            "email",
            "is_guest",
            "has_password",
            "answers",
            "full_name",
            "organization",
            "role",
            "preferred_home",
            "created_at",
            "last_seen_at",
        ]
        read_only_fields = [
            "id",
            "public_id",
            "email",
            "is_guest",
            "created_at",
            "last_seen_at",
        ]

    def validate_full_name(self, value):
        return value.strip()

    def validate_organization(self, value):
        return value.strip()

    def validate_role(self, value):
        return value.strip()

from rest_framework import serializers

from .models import User


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "supabase_id",
            "email",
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
            "supabase_id",
            "email",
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

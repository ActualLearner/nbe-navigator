from documents.models import Source
from rest_framework import serializers

from .models import AlertSubscription


class AlertSubscriptionSerializer(serializers.ModelSerializer):
    # NULL/omitted slug = all-sources subscription.
    source = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Source.objects.all(),
        allow_null=True,
        required=False,
    )
    source_name = serializers.CharField(source="source.name", read_only=True)

    class Meta:
        model = AlertSubscription
        fields = ["id", "source", "source_name", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_source(self, slug):
        if slug is None:
            return None
        return slug

    def create(self, validated_data):
        # Idempotent opt-in: re-subscribing returns the existing row.
        subscription, _ = AlertSubscription.objects.get_or_create(
            user=self.context["request"].user, source=validated_data.get("source")
        )
        return subscription

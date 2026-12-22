from rest_framework import serializers

from documents.models import Document, Source

from .models import AlertDelivery, AlertSubscription, WatchlistEntry


class AlertSubscriptionSerializer(serializers.ModelSerializer):
    # NULL/omitted slug = all-sources subscription.
    source = serializers.SlugRelatedField(  # type: ignore[assignment]  # shadows Field.source; DRF allows it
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


class WatchlistEntrySerializer(serializers.ModelSerializer):
    document_id = serializers.IntegerField(write_only=True, required=False)
    document = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = WatchlistEntry
        fields = ["id", "document_id", "document", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        doc_id = (
            attrs.get("document_id")
            or self.initial_data.get("document_id")
            or self.initial_data.get("document")
        )
        if not doc_id:
            raise serializers.ValidationError(
                {"document_id": "This field is required."}
            )
        try:
            attrs["document"] = (
                Document.objects.publications().select_related("source").get(pk=doc_id)
            )
        except Document.DoesNotExist:
            raise serializers.ValidationError(
                {"document_id": "Document not found."}
            ) from None
        return attrs

    def get_document(self, obj: WatchlistEntry):
        doc = obj.document
        return {
            "id": doc.id,
            "title": doc.title or doc.filename,
            "filename": doc.filename,
            "category": doc.category or "Uncategorised",
            "publication_date": doc.publication_date,
            "source": doc.source.slug if doc.source else None,
            "source_name": doc.source.name if doc.source else None,
        }

    def create(self, validated_data):
        user = self.context["request"].user
        entry, created = WatchlistEntry.objects.get_or_create(
            user=user,
            document=validated_data["document"],
        )
        self._created = created
        return entry


class AlertInboxSerializer(serializers.ModelSerializer):
    document_id = serializers.IntegerField(source="event.document.id", read_only=True)
    document_title = serializers.CharField(
        source="event.document.title", read_only=True, default=""
    )
    document_filename = serializers.CharField(
        source="event.document.filename", read_only=True, default=""
    )
    source_name = serializers.CharField(
        source="event.source.name", read_only=True, default=""
    )
    source_slug = serializers.CharField(
        source="event.source.slug", read_only=True, default=""
    )
    event_type = serializers.CharField(
        source="event.event_type", read_only=True, default="new_in_source"
    )
    changed_law_title = serializers.CharField(
        source="event.amended_document.title", read_only=True, default=""
    )
    publication_date = serializers.DateField(
        source="event.document.publication_date", read_only=True, default=None
    )
    category = serializers.CharField(
        source="event.document.category", read_only=True, default=""
    )
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = AlertDelivery
        fields = [
            "id",
            "document_id",
            "document_title",
            "document_filename",
            "source_name",
            "source_slug",
            "event_type",
            "changed_law_title",
            "publication_date",
            "category",
            "status",
            "sent_at",
            "read_at",
            "is_read",
            "created_at",
        ]
        read_only_fields = fields

    def get_is_read(self, obj: AlertDelivery) -> bool:
        return obj.read_at is not None

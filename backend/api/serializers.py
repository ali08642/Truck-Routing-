import re
from datetime import datetime

from rest_framework import serializers

MAX_LOAD_LB = 120_000  # well above the 80,000 lb US legal limit, to allow permits


class DepartureDateTimeField(serializers.Field):
    """Accept naive origin-local datetime-local values or offset-aware ISO timestamps."""

    pattern = re.compile(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$"
    )

    def to_internal_value(self, value):
        if not isinstance(value, str) or not self.pattern.fullmatch(value):
            raise serializers.ValidationError("Use YYYY-MM-DDTHH:MM or an ISO datetime with an offset.")
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid departure date and time.") from exc

    def to_representation(self, value):
        return value.isoformat()


class AnalyzeRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure_time = DepartureDateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
    spacing_miles = serializers.ChoiceField(choices=("auto", 10, 25, 50), default="auto")

    def validate(self, data):
        if data["origin"].strip().lower() == data["destination"].strip().lower():
            raise serializers.ValidationError("Origin and destination must be different.")
        return data

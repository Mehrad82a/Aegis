from rest_framework import serializers



class TransactionSearchQuerySerializer(serializers.Serializer):
    q = serializers.CharField(max_length=120, required=False, allow_blank=True)
    currency = serializers.ChoiceField(
        choices=[('USD', 'USD'), ('EUR', 'EUR'), ('GBP', 'GBP')],
        required=False,
    )
    status = serializers.ChoiceField(
        choices=[
            ('INITIATED', 'INITIATED'),
            ('SETTLED', 'SETTLED'),
            ('REJECTED', 'REJECTED'),
            ('REVERSED', 'REVERSED'),
        ],
        required=False,
    )
    min_amount = serializers.DecimalField(max_digits=20, decimal_places=4, required=False)
    max_amount = serializers.DecimalField(max_digits=20, decimal_places=4, required=False)
    date_from = serializers.DateTimeField(required=False)
    date_to = serializers.DateTimeField(required=False)
    page = serializers.IntegerField(min_value=1, default=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=20, required=False)


class FinancialSummaryQuerySerializer(serializers.Serializer):
    currency = serializers.ChoiceField(
        choices=[('USD', 'USD'), ('EUR', 'EUR'), ('GBP', 'GBP')],
        required=False,
    )
    date_from = serializers.DateTimeField(required=False)
    date_to = serializers.DateTimeField(required=False)



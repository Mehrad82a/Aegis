from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.search_analytics.selectors.selector import TransactionSearchSelector
from modules.search_analytics.serializers import (
    FinancialSummaryQuerySerializer,
    TransactionSearchQuerySerializer,
)



class TransactionSearchAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[TransactionSearchQuerySerializer],
        responses={200: None},
        summary='Full-text fuzzy search and financial aggregations over transactions',
    )
    def get(self, request: Request) -> Response:
        serializer = TransactionSearchQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data

        date_from = params['date_from'].isoformat() if params.get('date_from') else None
        date_to = params['date_to'].isoformat() if params.get('date_to') else None

        selector = TransactionSearchSelector()
        result = selector.search_transactions(
            organization_id=request.user.organization_id,
            query=params.get('q'),
            currency=params.get('currency'),
            status_filter=params.get('status'),
            min_amount=params.get('min_amount'),
            max_amount=params.get('max_amount'),
            date_from=date_from,
            date_to=date_to,
            page=params.get('page', 1),
            page_size=params.get('page_size', 20),
        )
        return Response(result, status=status.HTTP_200_OK)



class FinancialSummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[FinancialSummaryQuerySerializer],
        responses={200: None},
        summary='Real-time financial volume, average size, and risk summary aggregations',
    )
    def get(self, request: Request) -> Response:
        serializer = FinancialSummaryQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data

        date_from = params['date_from'].isoformat() if params.get('date_from') else None
        date_to = params['date_to'].isoformat() if params.get('date_to') else None

        selector = TransactionSearchSelector()
        result = selector.get_financial_summary(
            organization_id=request.user.organization_id,
            currency=params.get('currency'),
            date_from=date_from,
            date_to=date_to,
        )
        return Response(result, status=status.HTTP_200_OK)



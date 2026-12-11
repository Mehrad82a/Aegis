from django.urls import path

from modules.search_analytics.views import (
    FinancialSummaryAPIView,
    TransactionSearchAPIView,
)

app_name = 'search_analytics'

urlpatterns = [
    path(
        'transactions/search/',
        TransactionSearchAPIView.as_view(),
        name='transaction-search',
    ),
    path(
        'transactions/summary/',
        FinancialSummaryAPIView.as_view(),
        name='transaction-summary',
    ),
]


from django.urls import path

from modules.transfers.views import (
    TransferDetailAPIView,
    TransferListCreateAPIView,
    TransferReverseAPIView,
)


app_name = 'transfers'


urlpatterns = [
    path('', TransferListCreateAPIView.as_view(), name='transfer-list-create'),
    path('<uuid:transfer_id>/', TransferDetailAPIView.as_view(), name='transfer-detail'),
    path(
        '<uuid:transfer_id>/reverse/',
        TransferReverseAPIView.as_view(),
        name='transfer-reverse',
    ),
]




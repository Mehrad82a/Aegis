from django.urls import path

from modules.ledger.views import (
    TrialBalanceAPIView,
    WalletBalanceAPIView,
    WalletFundAPIView,
    WalletListCreateAPIView,
    WalletStatementAPIView,
)


app_name = 'ledger'


urlpatterns = [
    path('wallets/', WalletListCreateAPIView.as_view(), name='wallet-list-create'),
    path(
        'wallets/<uuid:wallet_id>/balance/',
        WalletBalanceAPIView.as_view(),
        name='wallet-balance',
    ),
    path(
        'wallets/<uuid:wallet_id>/fund/',
        WalletFundAPIView.as_view(),
        name='wallet-fund',
    ),
    path(
        'wallets/<uuid:wallet_id>/statement/',
        WalletStatementAPIView.as_view(),
        name='wallet-statement',
    ),
    path('trial-balance/', TrialBalanceAPIView.as_view(), name='trial-balance'),
]


from uuid import UUID
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.ledger.models import AccountType, CurrencyCode
from modules.ledger.selectors.selector import (
    get_journal_entry_by_id,
    get_organization_trial_balance,
    get_organization_wallets,
    get_wallet_by_id,
    get_wallet_cached_balance,
    get_wallet_postings,
)
from modules.ledger.serializers import (
    JournalEntryOutputSerializer,
    LedgerPostingOutputSerializer,
    WalletAccountOutputSerializer,
    WalletCreateInputSerializer,
    WalletFundInputSerializer,
)
from modules.ledger.services.service import LedgerService



class WalletListCreateAPIView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = WalletAccountOutputSerializer

    def get_queryset(self):
        user = self.request.user
        mine_only = self.request.query_params.get('mine', '').lower() == 'true'
        owner_filter = user.id if (mine_only or user.role == 'MEMBER') else None
        return get_organization_wallets(
            organization_id=user.organization_id,
            owner_user_id=owner_filter,
        )

    @extend_schema(
        request=WalletCreateInputSerializer,
        responses={201: WalletAccountOutputSerializer},
        summary='Create a new user wallet account in the authenticated organization',
    )
    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = WalletCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        wallet = LedgerService.create_wallet_account(
            organization_id=request.user.organization_id,
            owner_user_id=request.user.id,
            account_type=AccountType.USER_WALLET,
            **serializer.validated_data,
        )

        return Response(
            WalletAccountOutputSerializer(wallet).data,
            status=status.HTTP_201_CREATED,
        )



class WalletBalanceAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: None},
        summary='Get Redis-cached wallet balance and optimistic version',
    )
    def get(self, request: Request, wallet_id: UUID) -> Response:
        balance_data = get_wallet_cached_balance(
            wallet_id=wallet_id,
            organization_id=request.user.organization_id,
        )
        if balance_data is None:
            raise NotFound('Wallet account not found.')

        return Response(balance_data, status=status.HTTP_200_OK)



class WalletFundAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=WalletFundInputSerializer,
        responses={201: JournalEntryOutputSerializer},
        summary='Fund a wallet via double-entry INITIAL_FUNDING journal entry',
    )
    def post(self, request: Request, wallet_id: UUID) -> Response:
        data = request.data.copy() if isinstance(request.data, dict) else {}
        header_key = request.headers.get('Idempotency-Key')
        if header_key and 'reference_code' not in data:
            data['reference_code'] = header_key

        serializer = WalletFundInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        journal_entry = LedgerService.fund_wallet(
            organization_id=request.user.organization_id,
            wallet_id=wallet_id,
            **serializer.validated_data,
        )
        refetched = get_journal_entry_by_id(
            journal_entry_id=journal_entry.id,
            organization_id=request.user.organization_id,
        )

        return Response(
            JournalEntryOutputSerializer(refetched).data,
            status=status.HTTP_201_CREATED,
        )



class WalletStatementAPIView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LedgerPostingOutputSerializer

    def get_queryset(self):
        wallet_id = self.kwargs['wallet_id']
        wallet = get_wallet_by_id(
            wallet_id=wallet_id,
            organization_id=self.request.user.organization_id,
        )
        if wallet is None:
            raise NotFound('Wallet account not found.')

        return get_wallet_postings(
            wallet_id=wallet_id,
            organization_id=self.request.user.organization_id,
        )



class TrialBalanceAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: None},
        summary='Verify zero-sum double-entry trial balance for the organization',
    )
    def get(self, request: Request) -> Response:
        currency = request.query_params.get('currency', CurrencyCode.USD)
        report = get_organization_trial_balance(
            organization_id=request.user.organization_id,
            currency=currency,
        )
        return Response(report, status=status.HTTP_200_OK)




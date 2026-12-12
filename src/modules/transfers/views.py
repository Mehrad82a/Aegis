from uuid import UUID
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.transfers.selectors.selector import (
    get_organization_transfers,
    get_transfer_by_id,
)
from modules.transfers.serializers import (
    TransferCreateInputSerializer,
    TransferOutputSerializer,
    TransferReverseInputSerializer,
)
from modules.transfers.services.service import TransferService


class TransferListCreateAPIView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TransferOutputSerializer

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        return get_organization_transfers(
            organization_id=self.request.user.organization_id,
            status_filter=status_filter,
        )

    @extend_schema(
        request=TransferCreateInputSerializer,
        responses={201: TransferOutputSerializer},
        summary='Execute an idempotent, fraud-checked double-entry wallet transfer',
    )
    def create(self, request: Request, *args, **kwargs) -> Response:
        data = request.data.copy() if isinstance(request.data, dict) else {}
        header_key = request.headers.get('Idempotency-Key')
        if header_key and 'idempotency_key' not in data:
            data['idempotency_key'] = header_key

        serializer = TransferCreateInputSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        transfer = TransferService.execute_transfer(
            organization_id=request.user.organization_id,
            initiator_user_id=request.user.id,
            **serializer.validated_data,
        )

        return Response(
            TransferOutputSerializer(transfer).data,
            status=status.HTTP_201_CREATED,
        )


class TransferDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: TransferOutputSerializer},
        summary='Retrieve transfer details by ID',
    )
    def get(self, request: Request, transfer_id: UUID) -> Response:
        transfer = get_transfer_by_id(
            transfer_id=transfer_id,
            organization_id=request.user.organization_id,
        )
        if transfer is None:
            raise NotFound('Transfer request not found.')

        return Response(TransferOutputSerializer(transfer).data, status=status.HTTP_200_OK)


class TransferReverseAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=TransferReverseInputSerializer,
        responses={200: TransferOutputSerializer},
        summary='Reverse a settled transfer with compensating double-entry postings',
    )
    def post(self, request: Request, transfer_id: UUID) -> Response:
        serializer = TransferReverseInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        transfer = TransferService.reverse_transfer(
            organization_id=request.user.organization_id,
            transfer_id=transfer_id,
            reason=serializer.validated_data['reason'],
        )

        return Response(TransferOutputSerializer(transfer).data, status=status.HTTP_200_OK)



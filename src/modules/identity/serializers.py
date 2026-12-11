from rest_framework import serializers

from modules.identity.models import (
    AuditLog,
    Organization,
    OrganizationTier,
    User,
    UserRole,
)


class OrganizationOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ['id', 'name', 'slug', 'tier', 'is_active', 'created_at']


class UserOutputSerializer(serializers.ModelSerializer):
    organization = OrganizationOutputSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            'id',
            'email',
            'full_name',
            'role',
            'is_active',
            'organization',
            'created_at',
        ]


class AuditLogOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            'id',
            'organization_id',
            'actor_user_id',
            'action',
            'target_type',
            'target_id',
            'metadata',
            'ip_address',
            'created_at',
        ]


class RegisterTenantInputSerializer(serializers.Serializer):
    organization_name = serializers.CharField(max_length=150)
    organization_slug = serializers.SlugField(max_length=64)
    tier = serializers.ChoiceField(
        choices=OrganizationTier.CHOICES,
        default=OrganizationTier.STANDARD,
        required=False,
    )
    email = serializers.EmailField(max_length=255)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)


class AddMemberInputSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    role = serializers.ChoiceField(
        choices=UserRole.CHOICES,
        default=UserRole.MEMBER,
        required=False,
    )


class LoginInputSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True)


class LogoutInputSerializer(serializers.Serializer):
    refresh = serializers.CharField()


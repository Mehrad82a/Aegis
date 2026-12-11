import uuid
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models




class OrganizationTier:
    STANDARD = 'STANDARD'
    ENTERPRISE = 'ENTERPRISE'
    VIP = 'VIP'

    CHOICES = [
        (STANDARD, 'Standard'),
        (ENTERPRISE, 'Enterprise'),
        (VIP, 'VIP'),
    ]


class UserRole:
    OWNER = 'OWNER'
    ADMIN = 'ADMIN'
    MEMBER = 'MEMBER'
    AUDITOR = 'AUDITOR'

    CHOICES = [
        (OWNER, 'Owner'),
        (ADMIN, 'Admin'),
        (MEMBER, 'Member'),
        (AUDITOR, 'Auditor'),
    ]


class Organization(models.Model):
    """
    Multi-tenant workspace isolating FinTech accounts, transfers, and audit logs.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=64, unique=True, db_index=True)
    tier = models.CharField(
        max_length=32,
        choices=OrganizationTier.CHOICES,
        default=OrganizationTier.STANDARD,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'identity_organization'
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} ({self.slug} - {self.tier})'


class UserManager(BaseUserManager):
    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra_fields,
    ) -> 'User':
        if not email or not email.strip():
            raise ValueError('Users must have a valid email address.')

        normalized_email = self.normalize_email(email.strip().lower())
        organization = extra_fields.get('organization')
        organization_id = extra_fields.get('organization_id')

        if organization is None and organization_id is None:
            raise ValueError('A user must belong to an organization.')

        user = self.model(email=normalized_email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        **extra_fields,
    ) -> 'User':
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', UserRole.OWNER)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        if (
            extra_fields.get('organization') is None
            and extra_fields.get('organization_id') is None
        ):
            system_org, _ = Organization.objects.get_or_create(
                slug='aegis-platform',
                defaults={
                    'name': 'AEGIS Platform Administration',
                    'tier': OrganizationTier.ENTERPRISE,
                },
            )
            extra_fields['organization'] = system_org

        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom UUID-backed User model scoped to a multi-tenant Organization.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name='users',
    )
    email = models.EmailField(max_length=255, unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=32,
        choices=UserRole.CHOICES,
        default=UserRole.MEMBER,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    class Meta:
        db_table = 'identity_user'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['organization', 'role'],
                name='idx_identity_org_role',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.email} ({self.role})'


class AuditLog(models.Model):
    """
    Immutable compliance & security audit log for multi-tenant identity events.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization_id = models.UUIDField(db_index=True)
    actor_user_id = models.UUIDField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=64)
    metadata = models.JSONField(default=dict)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'identity_audit_log'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['organization_id', '-created_at'],
                name='idx_audit_org_created',
            ),
        ]

    def __str__(self) -> str:
        return f'[{self.action}] org={self.organization_id} target={self.target_type}:{self.target_id}'


from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from modules.identity.models import AuditLog, Organization, User


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'slug', 'tier', 'is_active', 'created_at']
    list_filter = ['tier', 'is_active']
    search_fields = ['name', 'slug']


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ['-created_at']
    list_display = ['id', 'email', 'full_name', 'organization', 'role', 'is_active', 'is_staff']
    list_filter = ['role', 'is_active', 'is_staff']
    search_fields = ['email', 'full_name']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Profile & Tenant', {'fields': ('full_name', 'organization', 'role')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('email', 'full_name', 'organization', 'role', 'password1', 'password2'),
            },
        ),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['id', 'organization_id', 'actor_user_id', 'action', 'target_type', 'created_at']
    list_filter = ['action', 'target_type']
    search_fields = ['organization_id', 'actor_user_id', 'target_id']
    readonly_fields = [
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


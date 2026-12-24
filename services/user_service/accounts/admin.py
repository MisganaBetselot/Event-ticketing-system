from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountAdmin(UserAdmin):
    # lets an admin change someone to gate staff
    list_display = ['username', 'email', 'role']
    fieldsets = UserAdmin.fieldsets + (('Role', {'fields': ['role']}),)

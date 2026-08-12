from rest_framework import permissions


class IsAnalyticsManager(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return (
            request.user.is_superuser
            or request.user.groups.filter(name="Analytics Managers").exists()
        )
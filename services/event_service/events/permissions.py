from rest_framework.permissions import SAFE_METHODS, BasePermission


def role_of(request):
    # the role comes from the token made by the user service
    return request.auth.get('role') if request.auth else None


def can_manage(request, event):
    if role_of(request) == 'admin':
        return True
    return role_of(request) == 'organizer' and str(event.organizer_id) == str(request.user.id)


class EventPermission(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return role_of(request) in ['organizer', 'admin']

    def has_object_permission(self, request, view, event):
        if request.method in SAFE_METHODS:
            return True
        return can_manage(request, event)

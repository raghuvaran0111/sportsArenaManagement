def admin_flags(request):
    user = getattr(request, 'user', None)
    is_admin_user = bool(
        user
        and user.is_authenticated
        and (user.is_superuser or user.groups.filter(name='Admin').exists())
    )
    return {'is_admin_user': is_admin_user}

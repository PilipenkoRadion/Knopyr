"""
Creates the three default permission groups (Admins / Analysts / Viewers)
automatically the first time migrations run for this app — this is what
satisfies the "permissions & groups" requirement without anyone having to
remember to run a manual command.

Analysts: can add/change channels & groups, trigger refresh, view metrics.
Viewers: read-only on everything.
Admins: full Django admin access (handled by is_staff/is_superuser, not
via this group, but the group still exists for consistent permission
assignment on custom models).
"""
from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.db.models.signals import post_migrate
from django.dispatch import receiver

GROUP_PERMISSIONS = {
    "Admins": None,  
    "Analysts": [
        ("functions_kronyr", "telegramchannels", ["add", "change", "view"]),
        ("functions_kronyr", "telegramgroups", ["add", "change", "view"]),
        ("analytics", "channelmetric", ["add", "view"]),
        ("analytics", "groupmetric", ["add", "view"]),
    ],
    "Viewers": [
        ("functions_kronyr", "telegramchannels", ["view"]),
        ("functions_kronyr", "telegramgroups", ["view"]),
        ("analytics", "channelmetric", ["view"]),
        ("analytics", "groupmetric", ["view"]),
    ],
}


@receiver(post_migrate)
def create_default_groups(sender, **kwargs):
    if sender.name not in ("accounts", "functions_kronyr", "analytics"):
        return

    for group_name, rules in GROUP_PERMISSIONS.items():
        group, _created = Group.objects.get_or_create(name=group_name)

        if rules is None:
            group.permissions.set(Permission.objects.all())
            continue

        perms = []
        for app_label, model_name, actions in rules:
            try:
                model = apps.get_model(app_label, model_name)
            except LookupError:
                continue 
            for action in actions:
                codename = f"{action}_{model_name}"
                try:
                    perms.append(Permission.objects.get(content_type__app_label=app_label, codename=codename))
                except Permission.DoesNotExist:
                    continue
        if perms:
            group.permissions.set(perms)

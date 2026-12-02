from datetime import timedelta

from django.db import migrations


def backfill_approved_membership_expirations(apps, schema_editor):
    MembershipApplication = apps.get_model('arena', 'MembershipApplication')
    database = schema_editor.connection.alias
    applications = MembershipApplication.objects.using(database).filter(
        status='approved',
        expires_at__isnull=True,
    )
    for application in applications.iterator():
        approved_at = application.reviewed_at or application.applied_at
        if approved_at is not None:
            MembershipApplication.objects.using(database).filter(
                pk=application.pk,
            ).update(expires_at=approved_at + timedelta(days=30))


class Migration(migrations.Migration):

    dependencies = [
        ('arena', '0008_normalize_booking_catalog'),
    ]

    operations = [
        migrations.RunPython(
            backfill_approved_membership_expirations,
            migrations.RunPython.noop,
        ),
    ]

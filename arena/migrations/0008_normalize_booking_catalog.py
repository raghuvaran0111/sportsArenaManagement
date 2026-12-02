import decimal

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q
from django.utils.text import slugify


SPORTS = [
    ('badminton', 'Badminton', 'Arena A', decimal.Decimal('400.00')),
    ('basketball', 'Basketball', 'Arena B', decimal.Decimal('800.00')),
    ('football', 'Football', 'Arena C', decimal.Decimal('1200.00')),
    ('cricket', 'Cricket', 'Arena D', decimal.Decimal('1500.00')),
    ('table-tennis', 'Table Tennis', 'Arena E', decimal.Decimal('300.00')),
]

FACILITIES = [
    ('equipment', 'Sports Equipment'),
    ('locker', 'Locker'),
    ('coach', 'Coach'),
]


def forwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    Arena = apps.get_model('arena', 'Arena')
    Sport = apps.get_model('arena', 'Sport')
    Facility = apps.get_model('arena', 'Facility')
    Booking = apps.get_model('arena', 'Booking')
    BookingFacility = apps.get_model('arena', 'BookingFacility')

    for code, name, arena_name, hourly_rate in SPORTS:
        arena, _ = Arena.objects.using(alias).get_or_create(name=arena_name)
        Sport.objects.using(alias).get_or_create(
            code=code,
            defaults={
                'name': name,
                'arena_id': arena.pk,
                'hourly_rate': hourly_rate,
                'is_active': True,
            },
        )

    facilities_by_name = {}
    facilities_by_code = {}
    for code, name in FACILITIES:
        facility, _ = Facility.objects.using(alias).get_or_create(
            code=code,
            defaults={'name': name, 'is_active': True},
        )
        facilities_by_name[name.casefold()] = facility
        facilities_by_code[code] = facility

    sports_by_code = {
        sport.code: sport
        for sport in Sport.objects.using(alias).all()
    }

    for booking in Booking.objects.using(alias).all().iterator():
        sport_code = (booking.sport or '').strip().lower()
        sport = sports_by_code.get(sport_code)
        if sport is None:
            arena_name = (booking.arena or '').strip() or 'Unassigned Arena'
            arena, _ = Arena.objects.using(alias).get_or_create(name=arena_name)
            sport_code = slugify(sport_code) or f'legacy-sport-{booking.pk}'
            sport, _ = Sport.objects.using(alias).get_or_create(
                code=sport_code,
                defaults={
                    'name': (booking.sport or '').strip() or 'Other',
                    'arena_id': arena.pk,
                    'hourly_rate': booking.hourly_rate or decimal.Decimal('0.00'),
                    'is_active': True,
                },
            )
            sports_by_code[sport.code] = sport

        booking.sport_ref_id = sport.pk
        if booking.membership not in ('yes', 'no'):
            booking.membership = 'no'
            booking.save(
                using=alias,
                update_fields=['sport_ref', 'membership'],
            )
        else:
            booking.save(using=alias, update_fields=['sport_ref'])

        for name in (booking.facilities_legacy or '').split(','):
            facility_name = name.strip()
            if not facility_name:
                continue
            facility = facilities_by_name.get(facility_name.casefold())
            if facility is None:
                facility = facilities_by_code.get(facility_name.lower())
            if facility is None:
                code = slugify(facility_name) or f'legacy-facility-{booking.pk}'
                facility, _ = Facility.objects.using(alias).get_or_create(
                    code=code,
                    defaults={'name': facility_name, 'is_active': True},
                )
                facilities_by_name[facility.name.casefold()] = facility
                facilities_by_code[facility.code] = facility
            BookingFacility.objects.using(alias).get_or_create(
                booking_id=booking.pk,
                facility_id=facility.pk,
            )


def backwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    Booking = apps.get_model('arena', 'Booking')

    for booking in Booking.objects.using(alias).select_related(
        'sport_ref__arena'
    ).iterator():
        booking.sport = booking.sport_ref.code
        booking.arena = booking.sport_ref.arena.name
        booking.facilities_legacy = ', '.join(
            booking.booking_facilities.using(alias)
            .select_related('facility')
            .order_by('facility__name')
            .values_list('facility__name', flat=True)
        )
        booking.save(
            using=alias,
            update_fields=['sport', 'arena', 'facilities_legacy'],
        )


class Migration(migrations.Migration):

    dependencies = [
        ('arena', '0007_alter_membershipapplication_status'),
    ]

    operations = [
        migrations.CreateModel(
            name='Arena',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                ('name', models.CharField(max_length=50, unique=True)),
                ('is_active', models.BooleanField(default=True)),
            ],
        ),
        migrations.CreateModel(
            name='Facility',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                ('code', models.SlugField(max_length=50, unique=True)),
                ('name', models.CharField(max_length=100, unique=True)),
                ('is_active', models.BooleanField(default=True)),
            ],
        ),
        migrations.CreateModel(
            name='Sport',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                ('code', models.SlugField(max_length=50, unique=True)),
                ('name', models.CharField(max_length=100)),
                (
                    'hourly_rate',
                    models.DecimalField(
                        decimal_places=2,
                        default=decimal.Decimal('0.00'),
                        max_digits=8,
                    ),
                ),
                ('is_active', models.BooleanField(default=True)),
                (
                    'arena',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name='sports',
                        to='arena.arena',
                    ),
                ),
            ],
            options={
                'constraints': [
                    models.CheckConstraint(
                        condition=Q(('hourly_rate__gte', 0)),
                        name='sport_hourly_rate_nonnegative',
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name='booking',
            name='sport_ref',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='+',
                to='arena.sport',
            ),
        ),
        migrations.RenameField(
            model_name='booking',
            old_name='facilities',
            new_name='facilities_legacy',
        ),
        migrations.CreateModel(
            name='BookingFacility',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                (
                    'booking',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='booking_facilities',
                        to='arena.booking',
                    ),
                ),
                (
                    'facility',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name='booking_facilities',
                        to='arena.facility',
                    ),
                ),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(
                        fields=('booking', 'facility'),
                        name='unique_booking_facility',
                    ),
                ],
            },
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(
            model_name='booking',
            name='sport',
        ),
        migrations.RemoveField(
            model_name='booking',
            name='arena',
        ),
        migrations.RemoveField(
            model_name='booking',
            name='facilities_legacy',
        ),
        migrations.RenameField(
            model_name='booking',
            old_name='sport_ref',
            new_name='sport',
        ),
        migrations.AlterField(
            model_name='booking',
            name='sport',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='bookings',
                to='arena.sport',
            ),
        ),
        migrations.AddField(
            model_name='booking',
            name='facilities',
            field=models.ManyToManyField(
                blank=True,
                related_name='bookings',
                through='arena.BookingFacility',
                to='arena.facility',
            ),
        ),
        migrations.AlterField(
            model_name='booking',
            name='membership',
            field=models.CharField(
                choices=[('yes', 'Yes'), ('no', 'No')],
                default='no',
                max_length=10,
            ),
        ),
        migrations.AddConstraint(
            model_name='membershipapplication',
            constraint=models.CheckConstraint(
                condition=Q(
                    ('status__in', ['pending', 'approved', 'rejected', 'cancelled'])
                ),
                name='membership_application_valid_status',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=Q(('hours__gt', 0)),
                name='booking_hours_gt_zero',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=Q(('players__isnull', True)) | Q(('players__gt', 0)),
                name='booking_players_gt_zero_or_null',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=(
                    Q(('hourly_rate__gte', 0))
                    & Q(('discount_amount__gte', 0))
                    & Q(('total_amount__gte', 0))
                ),
                name='booking_amounts_nonnegative',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=Q(('membership__in', ['yes', 'no'])),
                name='booking_valid_membership_value',
            ),
        ),
    ]

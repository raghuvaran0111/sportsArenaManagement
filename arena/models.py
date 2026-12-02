
from datetime import timedelta
from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.conf import settings
from django.utils import timezone


class Arena(models.Model):
    name = models.CharField(max_length=50, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Sport(models.Model):
    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    arena = models.ForeignKey(
        Arena,
        on_delete=models.PROTECT,
        related_name='sports',
    )
    hourly_rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(hourly_rate__gte=0),
                name='sport_hourly_rate_nonnegative',
            ),
        ]

    def __str__(self):
        return self.name


class Facility(models.Model):
    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class UserProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile'
    )
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    profile_image = models.ImageField(
        upload_to='profile_images/',
        blank=True,
    )

    def __str__(self):
        return f"{self.name} ({self.user.username})"


class MembershipApplication(models.Model):

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='membership_application'
    )
    name = models.CharField(max_length=100)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=15)
    aadhar_image = models.ImageField(upload_to='aadhar_images/')
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING
    )
    membership_id = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True
    )
    applied_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    @property
    def effective_expires_at(self):
        if self.expires_at is not None:
            return self.expires_at
        if self.status != self.STATUS_APPROVED:
            return None
        approved_at = self.reviewed_at or self.applied_at
        if approved_at is None:
            return None
        return approved_at + timedelta(days=30)

    @property
    def is_expired(self):
        if self.status != self.STATUS_APPROVED:
            return False
        expires_at = self.effective_expires_at
        return expires_at is None or timezone.now() >= expires_at

    @property
    def is_active_member(self):
        return (
            self.status == self.STATUS_APPROVED
            and bool(self.membership_id)
            and not self.is_expired
        )

    def __str__(self):
        return f"{self.name} ({self.status})"

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=[
                    'pending',
                    'approved',
                    'rejected',
                    'cancelled',
                ]),
                name='membership_application_valid_status',
            ),
        ]


class Booking(models.Model):
    MEMBERSHIP_CHOICES = [
        ('yes', 'Yes'),
        ('no', 'No'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    sport = models.ForeignKey(
        Sport,
        on_delete=models.PROTECT,
        related_name='bookings',
    )
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=15, blank=True)

    date = models.DateField()
    time = models.TimeField(null=True, blank=True)

    players = models.IntegerField(null=True, blank=True)
    hours = models.IntegerField()

    membership = models.CharField(
        max_length=10,
        choices=MEMBERSHIP_CHOICES,
        default='no',
    )
    membership_id = models.CharField(max_length=20, blank=True)
    facilities = models.ManyToManyField(
        Facility,
        through='BookingFacility',
        related_name='bookings',
        blank=True,
    )

    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    message = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(hours__gt=0),
                name='booking_hours_gt_zero',
            ),
            models.CheckConstraint(
                condition=Q(players__isnull=True) | Q(players__gt=0),
                name='booking_players_gt_zero_or_null',
            ),
            models.CheckConstraint(
                condition=(
                    Q(hourly_rate__gte=0)
                    & Q(discount_amount__gte=0)
                    & Q(total_amount__gte=0)
                ),
                name='booking_amounts_nonnegative',
            ),
            models.CheckConstraint(
                condition=Q(membership__in=['yes', 'no']),
                name='booking_valid_membership_value',
            ),
        ]

    def __str__(self):
        return self.name


class BookingFacility(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name='booking_facilities',
    )
    facility = models.ForeignKey(
        Facility,
        on_delete=models.PROTECT,
        related_name='booking_facilities',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('booking', 'facility'),
                name='unique_booking_facility',
            ),
        ]

    def __str__(self):
        return f"{self.booking_id}: {self.facility}"

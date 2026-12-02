from datetime import timedelta

from django.contrib import admin
from django.utils import timezone
from .models import (
    Arena,
    Booking,
    BookingFacility,
    Facility,
    MembershipApplication,
    Sport,
    UserProfile,
)


class BookingFacilityInline(admin.TabularInline):
    model = BookingFacility
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    exclude = ('facilities',)
    inlines = [BookingFacilityInline]
    list_display = ('id', 'name', 'sport', 'date', 'hours', 'total_amount')
    list_select_related = ('sport', 'sport__arena')


@admin.register(Sport)
class SportAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'arena', 'hourly_rate', 'is_active')
    list_filter = ('arena', 'is_active')
    search_fields = ('name', 'code', 'arena__name')


@admin.register(Arena)
class ArenaAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active')
    list_filter = ('is_active',)


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'is_active')
    list_filter = ('is_active',)


@admin.register(BookingFacility)
class BookingFacilityAdmin(admin.ModelAdmin):
    list_display = ('booking', 'facility')
    list_select_related = ('booking', 'facility')


admin.site.register(UserProfile)


@admin.register(MembershipApplication)
class MembershipApplicationAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        if (
            obj.status == MembershipApplication.STATUS_APPROVED
            and obj.expires_at is None
        ):
            previous_status = None
            if change:
                previous_status = (
                    MembershipApplication.objects
                    .filter(pk=obj.pk)
                    .values_list('status', flat=True)
                    .first()
                )
            if previous_status != MembershipApplication.STATUS_APPROVED:
                obj.reviewed_at = timezone.now()
            elif obj.reviewed_at is None:
                obj.reviewed_at = timezone.now()
            obj.expires_at = (
                obj.reviewed_at or timezone.now()
            ) + timedelta(days=30)
        super().save_model(request, obj, form, change)

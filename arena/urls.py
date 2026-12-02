from django.urls import path
from . import views

urlpatterns = [
    # Home and arenas
    path('', views.home, name='home'),
    path('arenas/', views.arenas, name='arenas'),
    path(
        'download/membership-facilities/',
        views.download_membership_pdf,
        name='download_membership_pdf',
    ),
    path(
        'download/rules/',
        views.download_rules_pdf,
        name='download_rules_pdf',
    ),

    # Authentication
    path('signup/', views.signup, name='signup'),
    path('login/', views.user_login, name='login'),
    path('admin-login/', views.admin_login, name='admin_login'),
    path('logout/', views.user_logout, name='logout'),
    path('profile/', views.edit_profile, name='profile'),

    # Membership
    path('membership/', views.apply_membership, name='apply_membership'),

    # Admin Dashboard & Membership Verification
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path(
        'admin-dashboard/user/<int:id>/edit/',
        views.admin_edit_user,
        name='admin_edit_user',
    ),
    path(
        'admin-dashboard/membership/<int:id>/aadhar/',
        views.download_aadhar,
        name='download_aadhar',
    ),
    path(
        'admin-dashboard/membership/<int:id>/grant/',
        views.grant_membership,
        name='grant_membership',
    ),
    path(
        'admin-dashboard/membership/<int:id>/reject/',
        views.reject_membership,
        name='reject_membership',
    ),
    path(
        'admin-dashboard/membership/<int:id>/cancel/',
        views.cancel_membership,
        name='cancel_membership',
    ),

    # Booking
    path('booking/', views.booking, name='booking'),
    path(
        'booking/booked-slots/',
        views.booked_slots_api,
        name='booked_slots_api',
    ),
    path(
        'booking/<int:id>/receipt/',
        views.download_booking_receipt,
        name='download_booking_receipt',
    ),
    path('view-bookings/', views.view_bookings, name='view_bookings'),
    path('update-booking/<int:id>/', views.update_booking, name='update_booking'),
    path('cancel-booking/<int:id>/', views.cancel_booking, name='cancel_booking'),
    path('delete-booking/<int:id>/', views.cancel_booking, name='delete_booking'),
]

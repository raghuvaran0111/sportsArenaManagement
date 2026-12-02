from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import tempfile

from django.contrib import admin
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import (
    Arena,
    Booking,
    BookingFacility,
    Facility,
    MembershipApplication,
    Sport,
    UserProfile,
)


def _make_test_image(name="aadhar.png"):
    buffer = BytesIO()
    image = Image.new("RGB", (60, 40), color=(40, 120, 200))
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/png")


class SportsArenaFeatureTests(TestCase):

    def _signup_user(
        self,
        username="player1",
        name="Raghuvaran S",
        email="raghu@example.com",
        phone="9876543210",
    ):
        return self.client.post(reverse('signup'), {
            'name': name,
            'email': email,
            'phone': phone,
            'username': username,
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })

    def test_signup_requires_name_email_phone_and_saves_profile(self):
        response = self.client.post(reverse('signup'), {
            'username': 'player1',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='player1').exists())

        response = self._signup_user()
        self.assertRedirects(response, reverse('home'))

        user = User.objects.get(username='player1')
        self.assertEqual(user.email, 'raghu@example.com')
        self.assertEqual(user.first_name, 'Raghuvaran S')
        profile = UserProfile.objects.get(user=user)
        self.assertEqual(profile.name, 'Raghuvaran S')
        self.assertEqual(profile.phone, '9876543210')

    def test_profile_updates_contact_details_used_in_downloadable_booking_receipt(self):
        self._signup_user(
            username='profile_player',
            name='Original Name',
            email='original@example.com',
            phone='9876543210',
        )

        profile_page = self.client.get(reverse('profile'))
        self.assertEqual(profile_page.status_code, 200)
        self.assertContains(profile_page, 'Original Name')
        self.assertContains(profile_page, 'original@example.com')

        updated_profile = self.client.post(reverse('profile'), {
            'name': 'Updated Player',
            'email': 'updated@example.com',
            'phone': '9123456789',
        })
        self.assertRedirects(updated_profile, reverse('profile'))
        user = User.objects.get(username='profile_player')
        self.assertEqual(user.email, 'updated@example.com')
        self.assertEqual(user.profile.name, 'Updated Player')
        self.assertEqual(user.profile.phone, '9123456789')

        booking_response = self.client.post(reverse('booking'), {
            'sport': 'badminton',
            'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'time': '14:00',
            'hours': '2',
            'membership': 'no',
        })
        self.assertContains(booking_response, 'Updated Player')
        self.assertContains(booking_response, 'updated@example.com')
        self.assertContains(booking_response, '9123456789')

        booking_obj = Booking.objects.get(user=user)
        receipt_response = self.client.get(
            reverse('download_booking_receipt', args=[booking_obj.id])
        )
        self.assertEqual(receipt_response.status_code, 200)
        self.assertEqual(receipt_response['Content-Type'], 'application/pdf')
        self.assertTrue(receipt_response.content.startswith(b'%PDF-1.4'))
        self.assertIn(b'Updated Player', receipt_response.content)
        self.assertIn(b'updated@example.com', receipt_response.content)
        self.assertIn(b'9123456789', receipt_response.content)
        self.assertIn(b'Badminton', receipt_response.content)
        self.assertIn(b'Arena A', receipt_response.content)

    def test_user_can_upload_view_and_delete_profile_image(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self._signup_user(username='image_player')
                profile = UserProfile.objects.get(user__username='image_player')

                invalid_upload = self.client.post(
                    reverse('profile'),
                    {
                        'name': profile.name,
                        'email': 'raghu@example.com',
                        'phone': profile.phone,
                        'profile_image': SimpleUploadedFile(
                            'not-an-image.txt',
                            b'not an image',
                            content_type='text/plain',
                        ),
                    },
                )
                self.assertEqual(invalid_upload.status_code, 200)
                profile.refresh_from_db()
                self.assertFalse(profile.profile_image)

                uploaded = self.client.post(
                    reverse('profile'),
                    {
                        'name': profile.name,
                        'email': 'raghu@example.com',
                        'phone': profile.phone,
                        'profile_image': _make_test_image('player.png'),
                    },
                )
                self.assertRedirects(uploaded, reverse('profile'))
                profile.refresh_from_db()
                saved_image_name = profile.profile_image.name
                self.assertTrue(profile.profile_image.storage.exists(saved_image_name))

                replaced = self.client.post(
                    reverse('profile'),
                    {
                        'name': profile.name,
                        'email': 'raghu@example.com',
                        'phone': profile.phone,
                        'profile_image': _make_test_image('replacement.png'),
                    },
                )
                self.assertRedirects(replaced, reverse('profile'))
                profile.refresh_from_db()
                self.assertNotEqual(profile.profile_image.name, saved_image_name)
                self.assertFalse(profile.profile_image.storage.exists(saved_image_name))
                saved_image_name = profile.profile_image.name

                profile_page = self.client.get(reverse('profile'))
                self.assertContains(profile_page, profile.profile_image.url)
                self.assertContains(profile_page, 'Remove current profile image')

                deleted = self.client.post(
                    reverse('profile'),
                    {
                        'name': profile.name,
                        'email': 'raghu@example.com',
                        'phone': profile.phone,
                        'remove_profile_image': 'on',
                    },
                )
                self.assertRedirects(deleted, reverse('profile'))
                profile.refresh_from_db()
                self.assertFalse(profile.profile_image)
                self.assertFalse(profile.profile_image.storage.exists(saved_image_name))

    def test_admin_can_view_and_delete_user_profile_image(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self._signup_user(username='admin_image_target')
                user = User.objects.get(username='admin_image_target')
                admin_user = User.objects.create_superuser(
                    'image_admin',
                    'admin@example.com',
                    'AdminPass123!',
                )
                self.client.logout()
                self.client.login(
                    username=admin_user.username,
                    password='AdminPass123!',
                )

                image_uploaded = self.client.post(
                    reverse('admin_edit_user', args=[user.id]),
                    {
                        'username': user.username,
                        'email': user.email,
                        'name': user.profile.name,
                        'phone': user.profile.phone,
                        'profile_image': _make_test_image('admin-managed.png'),
                    },
                )
                self.assertRedirects(image_uploaded, reverse('admin_dashboard'))
                profile = UserProfile.objects.get(user=user)
                saved_image_name = profile.profile_image.name
                self.assertTrue(profile.profile_image.storage.exists(saved_image_name))

                edit_page = self.client.get(
                    reverse('admin_edit_user', args=[user.id])
                )
                self.assertContains(edit_page, profile.profile_image.url)
                self.assertContains(edit_page, 'Remove current profile image')

                image_deleted = self.client.post(
                    reverse('admin_edit_user', args=[user.id]),
                    {
                        'username': user.username,
                        'email': user.email,
                        'name': user.profile.name,
                        'phone': user.profile.phone,
                        'remove_profile_image': 'on',
                    },
                )
                self.assertRedirects(image_deleted, reverse('admin_dashboard'))
                profile.refresh_from_db()
                self.assertFalse(profile.profile_image)
                self.assertFalse(profile.profile_image.storage.exists(saved_image_name))

    def test_home_sections_and_pdf_downloads(self):
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'Membership Facilities')
        self.assertContains(home_resp, 'Sports Arena Rules')
        self.assertContains(home_resp, reverse('download_membership_pdf'))
        self.assertContains(home_resp, reverse('download_rules_pdf'))

        mem_pdf = self.client.get(reverse('download_membership_pdf'))
        self.assertEqual(mem_pdf.status_code, 200)
        self.assertEqual(mem_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(mem_pdf.content.startswith(b'%PDF-1.4'))
        self.assertIn(b'10% Discount', mem_pdf.content)
        self.assertIn(b'Free Lockers', mem_pdf.content)

        rules_pdf = self.client.get(reverse('download_rules_pdf'))
        self.assertEqual(rules_pdf.status_code, 200)
        self.assertEqual(rules_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(rules_pdf.content.startswith(b'%PDF-1.4'))
        self.assertIn(b'Basketball', rules_pdf.content)
        self.assertIn(b'Badminton', rules_pdf.content)
        self.assertIn(b'Football', rules_pdf.content)
        self.assertIn(b'Cricket', rules_pdf.content)
        self.assertIn(b'Table Tennis', rules_pdf.content)

    def test_normalized_catalog_relationships_and_booking_hours_constraint(self):
        self.assertEqual(Arena.objects.count(), 5)
        self.assertEqual(Sport.objects.count(), 5)
        self.assertEqual(Facility.objects.count(), 3)

        booking = Booking.objects.create(
            name='Catalog Test',
            email='catalog@example.com',
            phone='',
            sport=Sport.objects.get(code='badminton'),
            date=timezone.localdate() + timedelta(days=1),
            hours=1,
        )
        facility = Facility.objects.get(code='equipment')
        booking.facilities.add(facility)

        self.assertEqual(list(booking.facilities.all()), [facility])
        self.assertTrue(
            BookingFacility.objects.filter(
                booking=booking,
                facility=facility,
            ).exists()
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Booking.objects.create(
                    name='Invalid Duration',
                    email='invalid@example.com',
                    phone='',
                    sport=Sport.objects.get(code='badminton'),
                    date=timezone.localdate() + timedelta(days=1),
                    hours=0,
                )

    def test_membership_application_admin_verification_and_booking_discount(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self._signup_user(
                    username='aarav',
                    name='Aarav Kumar',
                    email='aarav@example.com',
                    phone='9123456789',
                )

                # Auto-fetched details shown on membership page
                mem_get = self.client.get(reverse('apply_membership'))
                self.assertEqual(mem_get.status_code, 200)
                self.assertContains(mem_get, 'Aarav Kumar')
                self.assertContains(mem_get, '9123456789')

                # User submits Aadhar image
                mem_post = self.client.post(reverse('apply_membership'), {
                    'aadhar_image': _make_test_image('aarav_aadhar.png'),
                })
                self.assertEqual(mem_post.status_code, 200)
                app = MembershipApplication.objects.get(user__username='aarav')
                self.assertEqual(app.name, 'Aarav Kumar')
                self.assertEqual(app.phone, '9123456789')
                self.assertEqual(app.status, MembershipApplication.STATUS_PENDING)

                # Non-admin cannot download aadhar or grant membership
                self.assertEqual(
                    self.client.get(reverse('download_aadhar', args=[app.id])).status_code,
                    403,
                )
                self.assertEqual(
                    self.client.post(reverse('grant_membership', args=[app.id])).status_code,
                    403,
                )

                # Admin logs in, downloads Aadhar, and grants membership
                User.objects.create_superuser('adminuser', 'admin@example.com', 'AdminPass123!')
                self.client.logout()
                self.client.login(username='adminuser', password='AdminPass123!')

                dash_resp = self.client.get(reverse('admin_dashboard'))
                self.assertEqual(dash_resp.status_code, 200)
                self.assertContains(dash_resp, 'Aarav Kumar')
                self.assertContains(dash_resp, reverse('download_aadhar', args=[app.id]))

                aadhar_dl = self.client.get(reverse('download_aadhar', args=[app.id]))
                self.assertEqual(aadhar_dl.status_code, 200)
                b''.join(aadhar_dl.streaming_content)
                aadhar_dl.close()

                grant_resp = self.client.post(reverse('grant_membership', args=[app.id]))
                self.assertRedirects(grant_resp, reverse('admin_dashboard'))
                app.refresh_from_db()
                self.assertEqual(app.status, MembershipApplication.STATUS_APPROVED)
                self.assertTrue(app.membership_id.startswith('SA-'))
                self.assertGreater(
                    app.expires_at,
                    timezone.now() + timedelta(days=29),
                )

                # User logs back in and sees unique Membership ID
                self.client.logout()
                self.client.login(username='aarav', password='StrongPass123!')
                mem_status = self.client.get(reverse('apply_membership'))
                self.assertContains(mem_status, app.membership_id)

                # Booking form has no arena select and hides personal inputs
                booking_get = self.client.get(reverse('booking'))
                self.assertEqual(booking_get.status_code, 200)
                self.assertNotContains(booking_get, 'name="arena"')
                self.assertNotContains(booking_get, 'name="name"')
                self.assertNotContains(booking_get, 'name="email"')
                self.assertNotContains(booking_get, 'name="phone"')

                # Booking with wrong membership ID fails
                bad_booking = self.client.post(reverse('booking'), {
                    'sport': 'badminton',
                    'date': '2026-12-01',
                    'time': '10:00',
                    'hours': '2',
                    'membership': 'yes',
                    'membership_id': 'SA-WRONG1',
                })
                self.assertEqual(bad_booking.status_code, 200)
                self.assertContains(bad_booking, 'Invalid or unapproved Membership ID')
                self.assertEqual(Booking.objects.count(), 0)

                # Booking with valid Membership ID applies 10% discount and saves facilities
                good_booking = self.client.post(reverse('booking'), {
                    'sport': 'badminton',
                    'date': '2026-12-01',
                    'time': '10:00',
                    'players': '4',
                    'hours': '2',
                    'membership': 'yes',
                    'membership_id': app.membership_id,
                    'facility': ['equipment', 'locker'],
                    'message': 'Need rackets',
                })
                self.assertEqual(good_booking.status_code, 200)
                self.assertContains(good_booking, 'Booking Receipt')
                booking_obj = Booking.objects.get(user__username='aarav')
                self.assertEqual(booking_obj.sport.arena.name, 'Arena A')
                self.assertEqual(booking_obj.hourly_rate, Decimal('400.00'))
                self.assertEqual(booking_obj.discount_amount, Decimal('80.00'))
                self.assertEqual(booking_obj.total_amount, Decimal('720.00'))
                self.assertSetEqual(
                    set(booking_obj.facilities.values_list('name', flat=True)),
                    {'Sports Equipment', 'Locker'},
                )
                self.assertEqual(
                    BookingFacility.objects.filter(booking=booking_obj).count(),
                    2,
                )
                self.assertEqual(booking_obj.membership_id, app.membership_id)

                # Download receipt PDF
                receipt_resp = self.client.get(
                    reverse('download_booking_receipt', args=[booking_obj.id])
                )
                self.assertEqual(receipt_resp.status_code, 200)
                self.assertEqual(receipt_resp['Content-Type'], 'application/pdf')
                self.assertTrue(receipt_resp.content.startswith(b'%PDF-1.4'))
                self.assertIn(b'720.00', receipt_resp.content)
                self.assertIn(b'Aarav Kumar', receipt_resp.content)

                app.expires_at = timezone.now() - timedelta(seconds=1)
                app.save(update_fields=['expires_at'])
                expired_status = self.client.get(reverse('apply_membership'))
                self.assertContains(expired_status, 'Your 30-day membership has expired')
                self.assertContains(expired_status, 'Submit Membership Application')
                renewed_application = self.client.post(reverse('apply_membership'), {
                    'aadhar_image': _make_test_image('aarav_renewal.png'),
                })
                self.assertEqual(renewed_application.status_code, 200)
                app.refresh_from_db()
                self.assertEqual(app.status, MembershipApplication.STATUS_PENDING)
                self.assertIsNone(app.membership_id)
                self.assertIsNone(app.expires_at)

    def test_standard_non_member_booking_and_update(self):
        self._signup_user(
            username='meera',
            name='Meera Nair',
            email='meera@example.com',
            phone='9988776655',
        )

        # Even if facility is submitted when membership='no', it is ignored and no discount is applied
        resp = self.client.post(reverse('booking'), {
            'sport': 'football',
            'date': (timezone.localdate() + timedelta(days=2)).isoformat(),
            'time': '23:00',
            'hours': '2',
            'membership': 'no',
            'facility': ['equipment'],
            'message': '',
        })
        self.assertEqual(resp.status_code, 200)
        booking_obj = Booking.objects.get(user__username='meera')
        self.assertEqual(booking_obj.sport.arena.name, 'Arena C')
        self.assertEqual(booking_obj.facilities.count(), 0)
        self.assertEqual(booking_obj.discount_amount, Decimal('0.00'))
        self.assertEqual(booking_obj.total_amount, Decimal('2400.00'))

        # Updating sport to table-tennis updates assigned arena and total automatically
        upd = self.client.post(reverse('update_booking', args=[booking_obj.id]), {
            'sport': 'table-tennis',
            'date': (timezone.localdate() + timedelta(days=3)).isoformat(),
            'time': '00:00',
            'hours': '3',
            'membership': 'no',
            'message': 'Evening session',
        })
        self.assertRedirects(upd, reverse('view_bookings'))
        booking_obj.refresh_from_db()
        self.assertEqual(booking_obj.sport.arena.name, 'Arena E')
        self.assertEqual(booking_obj.total_amount, Decimal('900.00'))

    def test_booking_window_and_other_users_see_conflicting_slots(self):
        self._signup_user(username='first_player')
        tomorrow = timezone.localdate() + timedelta(days=1)

        for booking_date in (
            timezone.localdate(),
            timezone.localdate() + timedelta(days=8),
        ):
            response = self.client.post(reverse('booking'), {
                'sport': 'badminton',
                'date': booking_date.isoformat(),
                'time': '14:00',
                'hours': '2',
                'membership': 'no',
            })
            self.assertContains(response, 'Bookings are allowed only for the next 7 days')
        self.assertEqual(Booking.objects.count(), 0)

        first_booking = self.client.post(reverse('booking'), {
            'sport': 'badminton',
            'date': tomorrow.isoformat(),
            'time': '14:00',
            'hours': '2',
            'membership': 'no',
        })
        self.assertContains(first_booking, 'Booking Receipt')

        schedule = self.client.get(reverse('booked_slots_api'), {
            'sport': 'badminton',
            'date': tomorrow.isoformat(),
        })
        self.assertEqual(schedule.status_code, 200)
        slot = schedule.json()['slots'][0]
        self.assertEqual(slot['start_offset_minutes'], 14 * 60)
        self.assertEqual(slot['end_offset_minutes'], 16 * 60)
        self.assertEqual(slot['label'], '2:00 PM to 4:00 PM (2 hrs)')

        self.client.logout()
        self._signup_user(
            username='second_player',
            email='second@example.com',
        )
        conflict = self.client.post(reverse('booking'), {
            'sport': 'badminton',
            'date': tomorrow.isoformat(),
            'time': '15:00',
            'hours': '1',
            'membership': 'no',
        })
        self.assertContains(conflict, 'Arena A is already booked from 2:00 PM to 4:00 PM')
        self.assertEqual(Booking.objects.count(), 1)

        all_day_booking = self.client.post(reverse('booking'), {
            'sport': 'badminton',
            'date': tomorrow.isoformat(),
            'time': '23:00',
            'hours': '1',
            'membership': 'no',
        })
        self.assertContains(all_day_booking, 'Booking Receipt')
        self.assertEqual(Booking.objects.count(), 2)

    def test_user_can_cancel_only_their_own_booking(self):
        self._signup_user(
            username='booking_owner',
            email='owner@example.com',
        )
        booking_response = self.client.post(reverse('booking'), {
            'sport': 'badminton',
            'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'time': '14:00',
            'hours': '2',
            'membership': 'no',
        })
        self.assertContains(booking_response, 'Booking Receipt')
        booking_obj = Booking.objects.get(user__username='booking_owner')
        self.assertContains(
            self.client.get(reverse('view_bookings')),
            'Cancel Booking',
        )
        self.assertRedirects(
            self.client.get(reverse('cancel_booking', args=[booking_obj.id])),
            reverse('view_bookings'),
        )
        self.assertTrue(Booking.objects.filter(id=booking_obj.id).exists())

        self.client.logout()
        self._signup_user(
            username='other_user',
            email='other@example.com',
        )
        forbidden_cancel = self.client.post(
            reverse('cancel_booking', args=[booking_obj.id])
        )
        self.assertEqual(forbidden_cancel.status_code, 404)
        self.assertTrue(Booking.objects.filter(id=booking_obj.id).exists())

        self.client.logout()
        self.client.login(username='booking_owner', password='StrongPass123!')
        cancel_response = self.client.post(
            reverse('cancel_booking', args=[booking_obj.id])
        )
        self.assertRedirects(cancel_response, reverse('view_bookings'))
        self.assertFalse(Booking.objects.filter(id=booking_obj.id).exists())

    def test_booking_date_and_sport_filters_are_scoped_by_role(self):
        self._signup_user(
            username='filter_player',
            name='Filter Player',
            email='filter@example.com',
        )
        player = User.objects.get(username='filter_player')
        target_date = timezone.localdate() + timedelta(days=2)
        next_date = target_date + timedelta(days=1)
        badminton = Sport.objects.get(code='badminton')
        football = Sport.objects.get(code='football')

        Booking.objects.create(
            user=player,
            name='Player Badminton Booking',
            email=player.email,
            phone='',
            sport=badminton,
            date=target_date,
            hours=1,
        )
        Booking.objects.create(
            user=player,
            name='Player Football Booking',
            email=player.email,
            phone='',
            sport=football,
            date=next_date,
            hours=1,
        )

        other_player = User.objects.create_user(
            username='other_filter_player',
            password='StrongPass123!',
        )
        Booking.objects.create(
            user=other_player,
            name='Other Player Booking',
            email='other@example.com',
            phone='',
            sport=badminton,
            date=target_date,
            hours=1,
        )

        filters = {
            'start_date': target_date.isoformat(),
            'end_date': target_date.isoformat(),
            'sport': str(badminton.id),
        }
        player_response = self.client.get(reverse('view_bookings'), filters)
        self.assertContains(player_response, 'Player Badminton Booking')
        self.assertNotContains(player_response, 'Player Football Booking')
        self.assertNotContains(player_response, 'Other Player Booking')

        invalid_range = self.client.get(
            reverse('view_bookings'),
            {
                'start_date': next_date.isoformat(),
                'end_date': target_date.isoformat(),
            },
        )
        self.assertContains(
            invalid_range,
            'The start date must be on or before the end date.',
        )

        self.client.logout()
        User.objects.create_superuser(
            'booking_filter_admin',
            'admin@example.com',
            'AdminPass123!',
        )
        self.client.login(
            username='booking_filter_admin',
            password='AdminPass123!',
        )
        admin_response = self.client.get(reverse('view_bookings'), filters)
        self.assertContains(admin_response, 'Player Badminton Booking')
        self.assertContains(admin_response, 'Other Player Booking')
        self.assertNotContains(admin_response, 'Player Football Booking')

    def test_admin_can_search_registered_users_by_name_and_id(self):
        target_user = User.objects.create_user(
            username='search_target',
            email='target@example.com',
            password='StrongPass123!',
        )
        UserProfile.objects.create(
            user=target_user,
            name='Searchable Person',
            phone='9876543210',
        )
        other_user = User.objects.create_user(
            username='search_other',
            email='other@example.com',
            password='StrongPass123!',
        )
        UserProfile.objects.create(
            user=other_user,
            name='Different Person',
            phone='9876543211',
        )
        User.objects.create_superuser(
            'user_search_admin',
            'admin@example.com',
            'AdminPass123!',
        )
        self.client.login(
            username='user_search_admin',
            password='AdminPass123!',
        )

        name_search = self.client.get(
            reverse('admin_dashboard'),
            {'user_search': 'Searchable Person'},
        )
        self.assertContains(name_search, 'search_target')
        self.assertNotContains(name_search, 'search_other')

        id_search = self.client.get(
            reverse('admin_dashboard'),
            {'user_search': str(target_user.id)},
        )
        self.assertContains(id_search, 'search_target')
        self.assertNotContains(id_search, 'search_other')

    def test_booking_filters_can_be_remembered_in_session_and_cleared(self):
        self._signup_user(
            username='session_filter_player',
            email='session-filter@example.com',
        )
        player = User.objects.get(username='session_filter_player')
        target_date = timezone.localdate() + timedelta(days=2)
        sport = Sport.objects.get(code='badminton')

        Booking.objects.create(
            user=player,
            name='Remembered Filter Booking',
            email=player.email,
            phone='',
            sport=sport,
            date=target_date,
            hours=1,
        )
        Booking.objects.create(
            user=player,
            name='Unfiltered Booking',
            email=player.email,
            phone='',
            sport=Sport.objects.get(code='football'),
            date=target_date + timedelta(days=1),
            hours=1,
        )

        filter_response = self.client.get(
            reverse('view_bookings'),
            {
                'start_date': target_date.isoformat(),
                'end_date': target_date.isoformat(),
                'sport': str(sport.id),
                'remember_filters': 'on',
            },
        )
        self.assertContains(filter_response, 'Remembered Filter Booking')
        self.assertNotContains(filter_response, 'Unfiltered Booking')
        self.assertEqual(
            self.client.session['booking_filters']['start_date'],
            target_date.isoformat(),
        )

        restored_response = self.client.get(reverse('view_bookings'))
        self.assertContains(restored_response, 'Remembered Filter Booking')
        self.assertNotContains(restored_response, 'Unfiltered Booking')
        self.assertContains(
            restored_response,
            'Remember these filters for this session',
        )

        clear_response = self.client.get(
            reverse('view_bookings'),
            {'clear_filters': '1'},
        )
        self.assertRedirects(clear_response, reverse('view_bookings'))
        self.assertNotIn('booking_filters', self.client.session)

        unfiltered_response = self.client.get(reverse('view_bookings'))
        self.assertContains(unfiltered_response, 'Remembered Filter Booking')
        self.assertContains(unfiltered_response, 'Unfiltered Booking')

    def test_admin_cannot_access_booking_or_membership_apply_and_sees_user_details(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self._signup_user(
                    username='vikram',
                    name='Vikram Rao',
                    email='vikram@example.com',
                    phone='9000011111',
                )
                self.client.post(reverse('apply_membership'), {
                    'aadhar_image': _make_test_image('vikram_aadhar.png'),
                })
                app = MembershipApplication.objects.get(user__username='vikram')
                self.assertIsNone(app.membership_id)
                self.assertEqual(
                    self.client.get(
                        reverse('admin_edit_user', args=[app.user_id])
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    self.client.post(
                        reverse('cancel_membership', args=[app.id])
                    ).status_code,
                    403,
                )

                User.objects.create_superuser('superadmin', 'admin@example.com', 'AdminPass123!')
                self.client.logout()
                self.client.login(username='superadmin', password='AdminPass123!')

                # Home, Arenas, View Bookings hide Book Now and Membership links for admin
                for route in ('home', 'arenas', 'view_bookings'):
                    resp = self.client.get(reverse(route))
                    self.assertEqual(resp.status_code, 200)
                    self.assertNotContains(resp, reverse('booking'))
                    self.assertNotContains(resp, reverse('apply_membership'))

                # Direct access to booking or apply_membership redirects admin to dashboard
                self.assertRedirects(
                    self.client.get(reverse('booking')),
                    reverse('admin_dashboard'),
                )
                self.assertRedirects(
                    self.client.get(reverse('apply_membership')),
                    reverse('admin_dashboard'),
                )

                # Admin dashboard displays user details and membership request without ID until granted
                dash = self.client.get(reverse('admin_dashboard'))
                self.assertContains(dash, 'Vikram Rao')
                self.assertContains(dash, 'vikram@example.com')
                self.assertContains(dash, '9000011111')
                self.assertContains(dash, 'Registered User Details')
                self.assertContains(
                    dash,
                    reverse('admin_edit_user', args=[app.user_id]),
                )

                # Rejecting leaves membership_id as None
                self.client.post(reverse('reject_membership', args=[app.id]))
                app.refresh_from_db()
                self.assertEqual(app.status, MembershipApplication.STATUS_REJECTED)
                self.assertIsNone(app.membership_id)

                # Granting generates unique membership_id
                self.client.post(reverse('grant_membership', args=[app.id]))
                app.refresh_from_db()
                self.assertEqual(app.status, MembershipApplication.STATUS_APPROVED)
                self.assertIsNotNone(app.membership_id)
                self.assertContains(
                    self.client.get(reverse('admin_dashboard')),
                    reverse('cancel_membership', args=[app.id]),
                )

                booking_obj = Booking.objects.create(
                    user=app.user,
                    name=app.name,
                    email=app.email,
                    phone=app.phone,
                    sport=Sport.objects.get(code='badminton'),
                    date=timezone.localdate() + timedelta(days=1),
                    time='14:00',
                    hours=2,
                )
                dashboard = self.client.get(reverse('admin_dashboard'))
                self.assertContains(dashboard, 'Cancel Booking')
                cancel_booking_response = self.client.post(
                    reverse('cancel_booking', args=[booking_obj.id]),
                    {'return_to': 'admin_dashboard'},
                )
                self.assertRedirects(
                    cancel_booking_response,
                    reverse('admin_dashboard'),
                )
                self.assertFalse(
                    Booking.objects.filter(id=booking_obj.id).exists()
                )

                cancel_membership_response = self.client.post(
                    reverse('cancel_membership', args=[app.id])
                )
                self.assertRedirects(
                    cancel_membership_response,
                    reverse('admin_dashboard'),
                )
                app.refresh_from_db()
                self.assertEqual(
                    app.status,
                    MembershipApplication.STATUS_CANCELLED,
                )
                self.assertIsNone(app.membership_id)
                self.assertIsNone(app.expires_at)
                self.assertFalse(app.is_active_member)

                edit_user_response = self.client.post(
                    reverse('admin_edit_user', args=[app.user_id]),
                    {
                        'username': 'vikram_updated',
                        'name': 'Vikram Updated',
                        'email': 'updated.vikram@example.com',
                        'phone': '9000022222',
                    },
                )
                self.assertRedirects(
                    edit_user_response,
                    reverse('admin_dashboard'),
                )
                app.user.refresh_from_db()
                app.user.profile.refresh_from_db()
                self.assertEqual(app.user.username, 'vikram_updated')
                self.assertEqual(app.user.email, 'updated.vikram@example.com')
                self.assertEqual(app.user.profile.name, 'Vikram Updated')
                self.assertEqual(app.user.profile.phone, '9000022222')

    def test_approved_membership_without_expiration_uses_review_date(self):
        user = User.objects.create_user(username='legacy_member')
        approved_at = timezone.now() - timedelta(days=2)
        application = MembershipApplication.objects.create(
            user=user,
            name='Legacy Member',
            email='legacy@example.com',
            phone='9876543210',
            aadhar_image='aadhar_images/legacy.png',
            status=MembershipApplication.STATUS_APPROVED,
            membership_id='SA-LEGACY',
            reviewed_at=approved_at,
        )

        self.assertEqual(
            application.effective_expires_at,
            approved_at + timedelta(days=30),
        )
        self.assertFalse(application.is_expired)
        self.assertTrue(application.is_active_member)

    def test_django_admin_approval_sets_membership_expiration(self):
        user = User.objects.create_user(username='admin_approval_member')
        application = MembershipApplication.objects.create(
            user=user,
            name='Admin Approval Member',
            email='admin-approval@example.com',
            phone='9876543210',
            aadhar_image='aadhar_images/admin-approval.png',
        )
        admin_user = User.objects.create_superuser(
            'membership_admin',
            'membership-admin@example.com',
            'AdminPass123!',
        )
        request = RequestFactory().post('/')
        request.user = admin_user
        application.status = MembershipApplication.STATUS_APPROVED

        admin.site._registry[MembershipApplication].save_model(
            request,
            application,
            form=None,
            change=True,
        )
        application.refresh_from_db()

        self.assertEqual(
            application.expires_at,
            application.reviewed_at + timedelta(days=30),
        )
        self.assertFalse(application.is_expired)


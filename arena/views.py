from datetime import date as date_cls, datetime, time as time_cls, timedelta
from decimal import Decimal
import os
import secrets

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import Group, User
from django.db.models import Q
from django.http import FileResponse, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .constants import (
    ARENA_RULES_SECTIONS,
    MEMBERSHIP_DISCOUNT_PERCENT,
    MEMBERSHIP_FACILITIES_SECTIONS,
)
from .forms import (
    AdminUserForm,
    BookingFilterForm,
    MembershipApplicationForm,
    UserProfileForm,
    UserSignupForm,
)
from .models import (
    Booking,
    Facility,
    MembershipApplication,
    Sport,
    UserProfile,
)
from .pdf_utils import build_pdf


# Check whether the user is an Admin
def is_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name='Admin').exists()
    )


def _get_user_contact_details(user):
    try:
        profile = user.profile
    except UserProfile.DoesNotExist:
        profile = None

    name = (
        profile.name
        if profile and profile.name
        else (user.get_full_name() or user.username)
    )
    email = user.email or ''
    phone = profile.phone if profile else ''
    return name, email, phone


def _generate_unique_membership_id():
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    while True:
        code = ''.join(secrets.choice(alphabet) for _ in range(6))
        candidate = f"SA-{code}"
        if not MembershipApplication.objects.filter(membership_id=candidate).exists():
            return candidate


def _booking_date_bounds():
    today = timezone.localdate()
    return today + timedelta(days=1), today + timedelta(days=7)


def _format_time_12h(dt_obj):
    return dt_obj.strftime("%I:%M %p").lstrip("0")


def _format_slot_range(start_dt, end_dt):
    start_str = _format_time_12h(start_dt)
    end_str = _format_time_12h(end_dt)
    if end_dt.date() > start_dt.date():
        return f"{start_str} to {end_str} (next day)"
    return f"{start_str} to {end_str}"


def _find_overlapping_booking(sport, booking_date, start_time, hours_val, exclude_id=None):
    new_start = datetime.combine(booking_date, start_time)
    new_end = new_start + timedelta(hours=hours_val)

    nearby = Booking.objects.filter(
        sport__arena_id=sport.arena_id,
        time__isnull=False,
    )
    if exclude_id is not None:
        nearby = nearby.exclude(id=exclude_id)

    for existing in nearby:
        existing_start = datetime.combine(existing.date, existing.time)
        existing_end = existing_start + timedelta(hours=existing.hours)
        if new_start < existing_end and new_end > existing_start:
            return existing, existing_start, existing_end
    return None


def _get_booked_slots_for_day(arena, target_date):
    day_start = datetime.combine(target_date, time_cls.min)
    day_end = day_start + timedelta(days=1)

    candidates = (
        Booking.objects.filter(
            sport__arena=arena,
            date__lte=target_date,
            time__isnull=False,
        )
        .order_by('date', 'time')
    )

    slots = []
    for item in candidates:
        start_dt = datetime.combine(item.date, item.time)
        end_dt = start_dt + timedelta(hours=item.hours)
        if start_dt < day_end and end_dt > day_start:
            slots.append({
                'id': item.id,
                'start_iso': start_dt.isoformat(),
                'end_iso': end_dt.isoformat(),
                'start_offset_minutes': int(
                    (start_dt - day_start).total_seconds() // 60
                ),
                'end_offset_minutes': int(
                    (end_dt - day_start).total_seconds() // 60
                ),
                'start_display': _format_time_12h(start_dt),
                'end_display': _format_time_12h(end_dt),
                'hours': item.hours,
                'label': f"{_format_slot_range(start_dt, end_dt)} ({item.hours} hr{'s' if item.hours != 1 else ''})",
            })
    return slots


def _calculate_booking_totals(sport, hours_val, is_verified_member):
    hourly_rate = sport.hourly_rate
    subtotal = hourly_rate * hours_val
    if is_verified_member:
        discount_amount = (
            subtotal * MEMBERSHIP_DISCOUNT_PERCENT / Decimal('100')
        ).quantize(Decimal('0.01'))
    else:
        discount_amount = Decimal('0.00')
    total_amount = subtotal - discount_amount
    return hourly_rate, discount_amount, total_amount


def _pdf_response(filename, pdf_bytes):
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# Home page
def home(request):
    membership_app = None
    if request.user.is_authenticated:
        try:
            membership_app = request.user.membership_application
        except MembershipApplication.DoesNotExist:
            membership_app = None
    return render(
        request,
        'arena/index.html',
        {'membership_app': membership_app},
    )


# Download Membership Facilities PDF
def download_membership_pdf(request):
    pdf_bytes = build_pdf(
        "Sports Arena - Membership Facilities",
        MEMBERSHIP_FACILITIES_SECTIONS,
    )
    return _pdf_response("membership_facilities.pdf", pdf_bytes)


# Download Arena Rules PDF
def download_rules_pdf(request):
    pdf_bytes = build_pdf(
        "Sports Arena - Facility Rules & Guidelines",
        ARENA_RULES_SECTIONS,
    )
    return _pdf_response("sports_arena_rules.pdf", pdf_bytes)


# Arenas page
def arenas(request):
    return render(request, 'arena/arenas.html')


@login_required(login_url='login')
def edit_profile(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'name': (request.user.get_full_name() or request.user.username)[:100],
            'phone': '',
        },
    )
    form = UserProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=profile,
        initial={'email': request.user.email},
    )

    if request.method == 'POST' and form.is_valid():
        form.save(request.user)
        messages.success(request, "Your profile has been updated.")
        return redirect('profile')

    return render(
        request,
        'arena/profile.html',
        {'form': form, 'profile': profile},
    )


# Signup - Normal Users
def signup(request):

    if request.user.is_authenticated:
        return redirect('home')

    form = UserSignupForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        user = form.save()

        user_group, created = Group.objects.get_or_create(name='User')
        user.groups.add(user_group)

        login(request, user)

        return redirect('home')

    return render(request, 'arena/signup.html', {'form': form})


# User Login
def user_login(request):

    if request.user.is_authenticated:
        if is_admin(request.user):
            return redirect('admin_dashboard')
        return redirect('home')

    form = AuthenticationForm(request, data=request.POST or None)

    if request.method == "POST" and form.is_valid():

        user = form.get_user()

        if is_admin(user):
            form.add_error(
                None,
                "This is an Admin account. Please use Admin Login."
            )
        else:
            login(request, user)
            return redirect('home')

    return render(request, 'arena/login.html', {'form': form})


# Admin Login
def admin_login(request):

    if request.user.is_authenticated:
        if is_admin(request.user):
            return redirect('admin_dashboard')
        return redirect('home')

    form = AuthenticationForm(request, data=request.POST or None)

    if request.method == "POST" and form.is_valid():

        user = form.get_user()

        if is_admin(user):
            login(request, user)
            return redirect('admin_dashboard')
        else:
            form.add_error(
                None,
                "You are not an Admin. Please use User Login."
            )

    return render(request, 'arena/admin_login.html', {'form': form})


# Logout
@login_required(login_url='login')
def user_logout(request):
    logout(request)
    return redirect('home')


# Apply for Membership
@login_required(login_url='login')
def apply_membership(request):
    if is_admin(request.user):
        return redirect('admin_dashboard')

    name, email, phone = _get_user_contact_details(request.user)
    try:
        application = request.user.membership_application
    except MembershipApplication.DoesNotExist:
        application = None

    can_apply = (
        application is None
        or application.status == MembershipApplication.STATUS_REJECTED
        or application.is_expired
    )
    message = ""
    form = MembershipApplicationForm()

    if request.method == "POST" and can_apply:
        form = MembershipApplicationForm(
            request.POST,
            request.FILES,
            instance=application,
        )
        if form.is_valid():
            app_obj = form.save(commit=False)
            app_obj.user = request.user
            app_obj.name = name
            app_obj.email = email
            app_obj.phone = phone
            app_obj.status = MembershipApplication.STATUS_PENDING
            app_obj.membership_id = None
            app_obj.reviewed_at = None
            app_obj.expires_at = None
            app_obj.applied_at = timezone.now()
            app_obj.save()
            application = app_obj
            can_apply = False
            message = "Your membership application has been submitted for admin verification."

    return render(
        request,
        'arena/membership.html',
        {
            'form': form,
            'application': application,
            'can_apply': can_apply,
            'message': message,
            'user_name': name,
            'user_email': email,
            'user_phone': phone,
        },
    )


# Admin Dashboard
@login_required(login_url='login')
def admin_dashboard(request):

    if not is_admin(request.user):
        return redirect('home')

    bookings = (
        Booking.objects.select_related('sport__arena')
        .prefetch_related('facilities')
        .order_by('-id')
    )
    membership_applications = (
        MembershipApplication.objects.select_related('user')
        .all()
        .order_by('-applied_at')
    )
    registered_users = (
        User.objects.filter(is_superuser=False)
        .exclude(groups__name='Admin')
        .select_related('profile', 'membership_application')
        .order_by('-date_joined')
    )
    user_search = request.GET.get('user_search', '').strip()
    if user_search:
        if user_search.isdigit() and len(user_search) <= 18:
            user_search_filter = (
                Q(id=int(user_search))
                | Q(username__iexact=user_search)
                | Q(profile__phone__exact=user_search)
            )
        else:
            user_search_filter = (
                Q(username__icontains=user_search)
                | Q(first_name__icontains=user_search)
                | Q(last_name__icontains=user_search)
                | Q(email__icontains=user_search)
                | Q(profile__name__icontains=user_search)
                | Q(profile__phone__icontains=user_search)
            )
        registered_users = registered_users.filter(
            user_search_filter
        ).distinct()
    registered_users = list(registered_users)

    return render(
        request,
        'arena/admin_dashboard.html',
        {
            'bookings': bookings,
            'membership_applications': membership_applications,
            'registered_users': registered_users,
            'registered_user_count': len(registered_users),
            'user_search': user_search,
        }
    )


# Admin: Edit registered user details
@login_required(login_url='login')
def admin_edit_user(request, id):
    if not is_admin(request.user):
        return HttpResponseForbidden("Administrator access required.")

    user = get_object_or_404(
        User.objects.filter(is_superuser=False).exclude(groups__name='Admin'),
        id=id,
    )
    form = AdminUserForm(
        request.POST or None,
        request.FILES or None,
        instance=user,
    )

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "User details have been updated.")
        return redirect('admin_dashboard')

    return render(
        request,
        'arena/admin_edit_user.html',
        {
            'form': form,
            'target_user': user,
            'profile': UserProfile.objects.filter(user=user).first(),
        },
    )


# Admin: Download Aadhar Image
@login_required(login_url='login')
def download_aadhar(request, id):
    if not is_admin(request.user):
        return HttpResponseForbidden("Administrator access required.")

    application = get_object_or_404(MembershipApplication, id=id)
    filename = os.path.basename(application.aadhar_image.name)
    return FileResponse(
        application.aadhar_image.open('rb'),
        as_attachment=True,
        filename=filename,
    )


# Admin: Grant Membership (valid for 30 days)
@login_required(login_url='login')
def grant_membership(request, id):
    if not is_admin(request.user):
        return HttpResponseForbidden("Administrator access required.")

    if request.method == "POST":
        application = get_object_or_404(MembershipApplication, id=id)
        now = timezone.now()
        if not application.membership_id or application.is_expired:
            application.membership_id = _generate_unique_membership_id()
        application.status = MembershipApplication.STATUS_APPROVED
        application.reviewed_at = now
        application.expires_at = now + timedelta(days=30)
        application.save()

    return redirect('admin_dashboard')


# Admin: Reject Membership
@login_required(login_url='login')
def reject_membership(request, id):
    if not is_admin(request.user):
        return HttpResponseForbidden("Administrator access required.")

    if request.method == "POST":
        application = get_object_or_404(MembershipApplication, id=id)
        application.status = MembershipApplication.STATUS_REJECTED
        application.membership_id = None
        application.reviewed_at = timezone.now()
        application.expires_at = None
        application.save()

    return redirect('admin_dashboard')


# Admin: Cancel a granted membership
@login_required(login_url='login')
def cancel_membership(request, id):
    if not is_admin(request.user):
        return HttpResponseForbidden("Administrator access required.")

    if request.method == "POST":
        application = get_object_or_404(
            MembershipApplication,
            id=id,
            status=MembershipApplication.STATUS_APPROVED,
        )
        application.status = MembershipApplication.STATUS_CANCELLED
        application.membership_id = None
        application.reviewed_at = timezone.now()
        application.expires_at = None
        application.save()

    return redirect('admin_dashboard')


# Booked Slots JSON API for Sport + Date
@login_required(login_url='login')
def booked_slots_api(request):
    sport_code = request.GET.get('sport', '').strip()
    date_str = request.GET.get('date', '').strip()

    sport = (
        Sport.objects.select_related('arena')
        .filter(code=sport_code, is_active=True)
        .first()
    )
    if sport is None:
        return JsonResponse({'error': 'Invalid sport.'}, status=400)

    try:
        target_date = date_cls.fromisoformat(date_str)
    except ValueError:
        return JsonResponse({'error': 'Invalid date.'}, status=400)

    min_date, max_date = _booking_date_bounds()
    within_window = min_date <= target_date <= max_date

    slots = _get_booked_slots_for_day(sport.arena, target_date)

    return JsonResponse({
        'sport': sport.name,
        'arena': sport.arena.name,
        'date': target_date.isoformat(),
        'within_window': within_window,
        'min_date': min_date.isoformat(),
        'max_date': max_date.isoformat(),
        'slots': slots,
    })


# Create Booking
@login_required(login_url='login')
def booking(request):

    if is_admin(request.user):
        return redirect('admin_dashboard')

    result = ""
    error = ""
    created_booking = None
    name, email, phone = _get_user_contact_details(request.user)
    min_date, max_date = _booking_date_bounds()
    form_data = {
        'sport': '',
        'date': '',
        'time': '',
        'players': '',
        'hours': '',
        'membership': 'no',
        'membership_id': '',
        'facilities': [],
        'message': '',
    }

    if request.method == "POST":

        sport = request.POST.get('sport', '').strip()
        sport_obj = (
            Sport.objects.select_related('arena')
            .filter(code=sport, is_active=True)
            .first()
        )
        date_str = request.POST.get('date', '').strip()
        time_str = request.POST.get('time', '').strip()
        players = request.POST.get('players') or None
        hours = request.POST.get('hours')
        membership = request.POST.get('membership', 'no')
        entered_membership_id = request.POST.get('membership_id', '').strip()
        selected_facilities = request.POST.getlist('facility')
        message = request.POST.get('message', '')

        form_data = {
            'sport': sport,
            'date': date_str,
            'time': time_str,
            'players': players or '',
            'hours': hours or '',
            'membership': membership if membership in ('yes', 'no') else 'no',
            'membership_id': entered_membership_id,
            'facilities': selected_facilities,
            'message': message,
        }

        if not sport or not date_str or not time_str or not hours:
            error = "Please enter all required details (sport, date, start time, and hours)."
        elif sport_obj is None:
            error = "Please select a valid sport."
        else:
            try:
                parsed_date = date_cls.fromisoformat(date_str)
            except ValueError:
                parsed_date = None

            try:
                parsed_time = time_cls.fromisoformat(time_str)
            except ValueError:
                parsed_time = None

            try:
                hours_val = int(hours)
            except (TypeError, ValueError):
                hours_val = 0

            if parsed_date is None:
                error = "Please enter a valid booking date."
            elif parsed_date < min_date or parsed_date > max_date:
                error = (
                    f"Bookings are allowed only for the next 7 days "
                    f"({min_date.strftime('%d-%m-%Y')} to {max_date.strftime('%d-%m-%Y')}). "
                    f"You cannot book for today or beyond 7 days."
                )
            elif parsed_time is None:
                error = "Please enter a valid booking start time."
            elif hours_val <= 0:
                error = "Please enter valid booking hours."
            else:
                if players is not None:
                    try:
                        players = int(players)
                    except (TypeError, ValueError):
                        players = None

                is_verified_member = False
                verified_membership_id = ''
                selected_facilities_to_add = []

                if membership == 'yes':
                    approved_app = MembershipApplication.objects.filter(
                        user=request.user,
                        status=MembershipApplication.STATUS_APPROVED,
                        membership_id__iexact=entered_membership_id,
                    ).first()
                    if not entered_membership_id or approved_app is None:
                        error = (
                            "Invalid or unapproved Membership ID. "
                            "Please enter the unique ID granted by the admin."
                        )
                    elif approved_app.is_expired:
                        error = (
                            "Your membership has expired after 30 days. "
                            "Please apply again on the Membership page."
                        )
                    else:
                        is_verified_member = True
                        verified_membership_id = approved_app.membership_id
                        selected_facilities_to_add = list(
                            Facility.objects.filter(
                                code__in=selected_facilities,
                                is_active=True,
                            )
                        )
                else:
                    membership = 'no'

                if not error:
                    hourly_rate, discount_amount, total_amount = (
                        _calculate_booking_totals(
                            sport_obj, hours_val, is_verified_member
                        )
                    )
                    conflict = _find_overlapping_booking(
                        sport_obj, parsed_date, parsed_time, hours_val
                    )
                    if conflict is not None:
                        _, conflict_start, conflict_end = conflict
                        error = (
                            f"{sport_obj.arena.name} is already booked from "
                            f"{_format_slot_range(conflict_start, conflict_end)}. "
                            f"Please choose a different time or duration."
                        )
                    else:
                        created_booking = Booking.objects.create(
                            user=request.user,
                            name=name,
                            email=email,
                            phone=phone,
                            sport=sport_obj,
                            date=parsed_date,
                            time=parsed_time,
                            players=players,
                            hours=hours_val,
                            membership=membership,
                            membership_id=verified_membership_id,
                            hourly_rate=hourly_rate,
                            discount_amount=discount_amount,
                            total_amount=total_amount,
                            message=message,
                        )
                        if is_verified_member:
                            created_booking.facilities.set(
                                selected_facilities_to_add
                            )
                        result = "Booking submitted successfully!"
                        form_data = {
                            'sport': '',
                            'date': '',
                            'time': '',
                            'players': '',
                            'hours': '',
                            'membership': 'no',
                            'membership_id': '',
                            'facilities': [],
                            'message': '',
                        }

    sports = list(
        Sport.objects.filter(is_active=True)
        .select_related('arena')
        .order_by('name')
    )
    sport_config = {
        sport.code: {
            'arena': sport.arena.name,
            'rate': float(sport.hourly_rate),
        }
        for sport in sports
    }

    return render(
        request,
        'arena/booking.html',
        {
            'result': result,
            'error': error,
            'created_booking': created_booking,
            'user_name': name,
            'user_email': email,
            'user_phone': phone,
            'sports': sports,
            'sport_config': sport_config,
            'facilities': Facility.objects.filter(is_active=True).order_by('name'),
            'min_date': min_date.isoformat(),
            'max_date': max_date.isoformat(),
            'form_data': form_data,
        }
    )


# Download Booking Receipt PDF
@login_required(login_url='login')
def download_booking_receipt(request, id):
    if is_admin(request.user):
        booking_obj = get_object_or_404(
            Booking.objects.select_related('sport__arena').prefetch_related(
                'facilities'
            ),
            id=id,
        )
    else:
        booking_obj = get_object_or_404(
            Booking.objects.select_related('sport__arena').prefetch_related(
                'facilities'
            ),
            id=id,
            user=request.user,
        )

    sport_label = booking_obj.sport.name
    facility_names = ', '.join(
        booking_obj.facilities.values_list('name', flat=True)
    ) or 'None'
    subtotal = booking_obj.hourly_rate * booking_obj.hours
    membership_status = (
        f"Yes (Member ID: {booking_obj.membership_id})"
        if booking_obj.membership == 'yes' and booking_obj.membership_id
        else "No (Standard Booking)"
    )

    sections = [
        (
            "Receipt & Customer Details",
            [
                f"Receipt / Booking ID: #{booking_obj.id}",
                f"Customer Name: {booking_obj.name}",
                f"Email: {booking_obj.email or 'N/A'}",
                f"Phone: {booking_obj.phone or 'N/A'}",
                f"Membership: {membership_status}",
            ],
        ),
        (
            "Booking Details",
            [
                f"Sport: {sport_label}",
                f"Assigned Arena: {booking_obj.sport.arena.name}",
                f"Booking Date: {booking_obj.date}",
                f"Preferred Time: {booking_obj.time or 'Not specified'}",
                f"Number of Players: {booking_obj.players or 'Not specified'}",
                f"Hours Booked: {booking_obj.hours}",
                f"Additional Requirements: {facility_names}",
                f"Additional Message: {booking_obj.message or 'None'}",
            ],
        ),
        (
            "Billing Summary",
            [
                f"Hourly Rate: Rs. {booking_obj.hourly_rate:.2f}",
                f"Subtotal ({booking_obj.hours} hr x Rs. {booking_obj.hourly_rate:.2f}): Rs. {subtotal:.2f}",
                f"Membership Discount (10%): - Rs. {booking_obj.discount_amount:.2f}",
                f"Total Payable Amount: Rs. {booking_obj.total_amount:.2f}",
            ],
        ),
    ]

    pdf_bytes = build_pdf("Sports Arena - Booking Receipt", sections)
    return _pdf_response(f"booking_receipt_{booking_obj.id}.pdf", pdf_bytes)


# View Bookings
@login_required(login_url='login')
def view_bookings(request):

    if request.GET.get('clear_filters') == '1':
        request.session.pop('booking_filters', None)
        messages.info(request, "Saved booking filters have been cleared.")
        return redirect('view_bookings')

    if is_admin(request.user):
        bookings = (
            Booking.objects.select_related('sport__arena')
            .prefetch_related('facilities')
            .order_by('-id')
        )
    else:
        bookings = (
            Booking.objects.filter(user=request.user)
            .select_related('sport__arena')
            .prefetch_related('facilities')
            .order_by('-id')
        )

    saved_filters = request.session.get('booking_filters')
    if request.GET:
        filter_form = BookingFilterForm(request.GET)
    elif saved_filters:
        filter_form = BookingFilterForm(saved_filters)
    else:
        filter_form = BookingFilterForm()

    if filter_form.is_bound and filter_form.is_valid():
        start_date = filter_form.cleaned_data['start_date']
        end_date = filter_form.cleaned_data['end_date']
        sport = filter_form.cleaned_data['sport']

        if start_date:
            bookings = bookings.filter(date__gte=start_date)
        if end_date:
            bookings = bookings.filter(date__lte=end_date)
        if sport:
            bookings = bookings.filter(sport=sport)

        if request.GET:
            if filter_form.cleaned_data['remember_filters']:
                request.session['booking_filters'] = {
                    'start_date': (
                        start_date.isoformat() if start_date else ''
                    ),
                    'end_date': end_date.isoformat() if end_date else '',
                    'sport': str(sport.pk) if sport else '',
                    'remember_filters': 'on',
                }
            else:
                request.session.pop('booking_filters', None)

    bookings = list(bookings)
    return render(
        request,
        'arena/view_bookings.html',
        {
            'bookings': bookings,
            'filter_form': filter_form,
            'matching_booking_count': len(bookings),
        },
    )


# Update Booking
@login_required(login_url='login')
def update_booking(request, id):

    user_is_admin = is_admin(request.user)

    if user_is_admin:
        booking_obj = get_object_or_404(Booking, id=id)
    else:
        booking_obj = get_object_or_404(
            Booking, id=id, user=request.user
        )

    min_date, max_date = _booking_date_bounds()
    error = ""

    if request.method == "POST":

        if user_is_admin:
            booking_obj.name = request.POST.get('name') or booking_obj.name
            booking_obj.email = request.POST.get('email') or booking_obj.email
            booking_obj.phone = request.POST.get('phone', booking_obj.phone)

        sport_code = request.POST.get(
            'sport',
            booking_obj.sport.code,
        ).strip()
        sport = (
            Sport.objects.select_related('arena')
            .filter(code=sport_code, is_active=True)
            .first()
        )
        if sport is None:
            error = "Please select a valid sport."

        date_str = request.POST.get('date', '').strip()
        time_str = request.POST.get('time', '').strip()

        parsed_date = None
        parsed_time = None
        if not error:
            try:
                parsed_date = date_cls.fromisoformat(date_str)
            except ValueError:
                parsed_date = None

            if parsed_date is None or parsed_date < min_date or parsed_date > max_date:
                error = (
                    f"Bookings are allowed only for the next 7 days "
                    f"({min_date.strftime('%d-%m-%Y')} to {max_date.strftime('%d-%m-%Y')})."
                )

        if not error:
            try:
                parsed_time = time_cls.fromisoformat(time_str)
            except ValueError:
                parsed_time = None
            if parsed_time is None:
                error = "Please enter a valid booking start time."

        try:
            hours_val = int(request.POST.get('hours', booking_obj.hours))
        except (TypeError, ValueError):
            hours_val = 0
        if not error and hours_val <= 0:
            error = "Please enter valid booking hours."

        players = request.POST.get('players') or None
        if players is not None:
            try:
                players = int(players)
            except (TypeError, ValueError):
                players = None

        membership = request.POST.get('membership', booking_obj.membership or 'no')
        is_verified_member = False
        verified_membership_id = ''

        if not error and membership == 'yes':
            entered_id = request.POST.get(
                'membership_id', booking_obj.membership_id
            ).strip()
            target_user = booking_obj.user or request.user
            approved_app = MembershipApplication.objects.filter(
                user=target_user,
                status=MembershipApplication.STATUS_APPROVED,
                membership_id__iexact=entered_id,
            ).first()
            if approved_app and approved_app.is_active_member:
                is_verified_member = True
                verified_membership_id = approved_app.membership_id
            elif approved_app and approved_app.is_expired:
                error = "Membership has expired after 30 days."
            else:
                error = "Invalid or unapproved Membership ID."

        if not error:
            hourly_rate, discount_amount, total_amount = (
                _calculate_booking_totals(
                    sport, hours_val, is_verified_member
                )
            )
            conflict = _find_overlapping_booking(
                sport,
                parsed_date,
                parsed_time,
                hours_val,
                exclude_id=booking_obj.id,
            )
            if conflict is not None:
                _, conflict_start, conflict_end = conflict
                error = (
                    f"{sport.arena.name} is already booked from "
                    f"{_format_slot_range(conflict_start, conflict_end)}. "
                    f"Please choose a different time or duration."
                )
            else:
                booking_obj.sport = sport
                booking_obj.date = parsed_date
                booking_obj.time = parsed_time
                booking_obj.players = players
                booking_obj.hours = hours_val
                booking_obj.membership = 'yes' if is_verified_member else 'no'
                booking_obj.membership_id = verified_membership_id
                booking_obj.hourly_rate = hourly_rate
                booking_obj.discount_amount = discount_amount
                booking_obj.total_amount = total_amount
                booking_obj.message = request.POST.get('message', '')
                booking_obj.save()
                if not is_verified_member:
                    booking_obj.facilities.clear()

                messages.success(request, "Booking details have been updated.")
                return redirect('view_bookings')

    return render(
        request,
        'arena/update_booking.html',
        {
            'booking': booking_obj,
            'user_is_admin': user_is_admin,
            'sports': Sport.objects.filter(is_active=True)
            .select_related('arena')
            .order_by('name'),
            'min_date': min_date.isoformat(),
            'max_date': max_date.isoformat(),
            'error': error,
        }
    )


# Cancel Booking
@login_required(login_url='login')
def cancel_booking(request, id):

    if is_admin(request.user):
        booking_obj = get_object_or_404(Booking, id=id)
    else:
        booking_obj = get_object_or_404(
            Booking, id=id, user=request.user
        )

    if request.method == "POST":
        booking_obj.delete()
        messages.success(request, "Booking has been cancelled.")

    if (
        is_admin(request.user)
        and request.POST.get('return_to') == 'admin_dashboard'
    ):
        return redirect('admin_dashboard')

    return redirect('view_bookings')

# Sports Arena Database Design

The application has seven domain tables. Django's `auth_user` is shown as an
external system table because the project requirements exclude Django system
tables from the application-table count.

## ER diagram

A zoomable Chen-notation image is available in
[Sports_Arena_ER_Diagram.svg](./Sports_Arena_ER_Diagram.svg).

```mermaid
erDiagram
    AUTH_USER ||--o| ARENA_USERPROFILE : has
    AUTH_USER ||--o| ARENA_MEMBERSHIPAPPLICATION : submits
    AUTH_USER o|--o{ ARENA_BOOKING : places
    ARENA_ARENA ||--o{ ARENA_SPORT : hosts
    ARENA_SPORT ||--o{ ARENA_BOOKING : booked_as
    ARENA_BOOKING ||--o{ ARENA_BOOKINGFACILITY : selects
    ARENA_FACILITY ||--o{ ARENA_BOOKINGFACILITY : included_in

    AUTH_USER {
        bigint id PK
    }
    ARENA_ARENA {
        bigint id PK
        varchar name UK
        boolean is_active
    }
    ARENA_SPORT {
        bigint id PK
        varchar code UK
        varchar name
        bigint arena_id FK
        decimal hourly_rate
        boolean is_active
    }
    ARENA_FACILITY {
        bigint id PK
        varchar code UK
        varchar name UK
        boolean is_active
    }
    ARENA_USERPROFILE {
        bigint id PK
        bigint user_id FK_UK
        varchar name
        varchar phone
    }
    ARENA_MEMBERSHIPAPPLICATION {
        bigint id PK
        bigint user_id FK_UK
        varchar name
        varchar email
        varchar phone
        varchar aadhar_image
        varchar status
        varchar membership_id UK
        datetime applied_at
        datetime reviewed_at
        datetime expires_at
    }
    ARENA_BOOKING {
        bigint id PK
        bigint user_id FK_NULL
        bigint sport_id FK
        varchar name
        varchar email
        varchar phone
        date date
        time time_NULL
        integer players_NULL
        integer hours
        varchar membership
        varchar membership_id
        decimal hourly_rate
        decimal discount_amount
        decimal total_amount
        text message
    }
    ARENA_BOOKINGFACILITY {
        bigint id PK
        bigint booking_id FK
        bigint facility_id FK
    }
```

`Booking.user_id` is nullable; deleting a user sets it to `NULL` so the booking
record can remain. `Booking.sport_id` points to `Sport`, and `Sport.arena_id`
points to `Arena`, so an arena is not redundantly stored on each booking.
`Booking.facilities` is many-to-many through the explicit `BookingFacility`
table.

## Relational schema

- **Arena**(`id` PK, `name` UNIQUE NOT NULL, `is_active` NOT NULL DEFAULT
  `TRUE`)
- **Sport**(`id` PK, `code` UNIQUE NOT NULL, `name` NOT NULL, `arena_id` FK
  → Arena.`id` NOT NULL, `hourly_rate` NOT NULL DEFAULT `0.00`,
  `is_active` NOT NULL DEFAULT `TRUE`)
- **Facility**(`id` PK, `code` UNIQUE NOT NULL, `name` UNIQUE NOT NULL,
  `is_active` NOT NULL DEFAULT `TRUE`)
- **UserProfile**(`id` PK, `user_id` FK → `auth_user`.`id` UNIQUE NOT NULL,
  `name` NOT NULL, `phone` NOT NULL)
- **MembershipApplication**(`id` PK, `user_id` FK → `auth_user`.`id` UNIQUE
  NOT NULL, `name` NOT NULL, `email` NOT NULL, `phone` NOT NULL,
  `aadhar_image` NOT NULL, `status` NOT NULL DEFAULT `'pending'`,
  `membership_id` UNIQUE NULL, `applied_at` NOT NULL,
  `reviewed_at` NULL, `expires_at` NULL)
- **Booking**(`id` PK, `user_id` FK → `auth_user`.`id` NULL,
  `sport_id` FK → Sport.`id` NOT NULL, `name` NOT NULL, `email` NOT NULL,
  `phone` NOT NULL, `date` NOT NULL, `time` NULL, `players` NULL,
  `hours` NOT NULL, `membership` NOT NULL DEFAULT `'no'`,
  `membership_id` NOT NULL, `hourly_rate` NOT NULL DEFAULT `0`,
  `discount_amount` NOT NULL DEFAULT `0`, `total_amount` NOT NULL DEFAULT `0`,
  `message` NOT NULL)
- **BookingFacility**(`id` PK, `booking_id` FK → Booking.`id` NOT NULL,
  `facility_id` FK → Facility.`id` NOT NULL, UNIQUE(`booking_id`,
  `facility_id`))

Primary keys are Django-generated `BigAutoField`s. Django's `blank=True`
controls form validation; database nullability is represented separately by
`NULL` above.

## Database constraints

- Unique values: arena name, sport code, facility code/name, and membership ID.
- One-to-one user links are unique: `UserProfile.user_id` and
  `MembershipApplication.user_id`.
- The `BookingFacility` pair is unique, preventing duplicate facility
  selections for the same booking.
- CHECK constraints enforce positive booking hours, positive-or-null player
  counts, nonnegative booking amounts and sport rates, and valid membership
  status/value sets.
- Required model fields are `NOT NULL`; optional timestamps, player count,
  booking time, membership ID, and booking user are nullable as documented.

## Normalization

- **1NF:** Each column contains one value. Facilities are no longer stored as a
  comma-separated string in a booking; each booking/facility association is a
  separate `BookingFacility` row.
- **2NF:** The tables use a single-column primary key, so non-key attributes
  depend on the whole key rather than part of a composite key. The junction
  table also has a unique booking/facility pair, so an association cannot be
  repeated.
- **3NF:** Arena details live in `Arena`; a sport references its arena, and a
  booking references its sport. Facility details live in `Facility`, not in a
  booking text field. A booking's rate and customer contact values are stored
  as booking-time snapshots intentionally: later edits to catalog prices or
  user contact details should not rewrite a past receipt. Membership
  applications similarly retain the applicant details supplied with that
  application.

This separation reduces update anomalies in catalog data and avoids
comma-separated facility values. The intentional booking/application snapshots
preserve historical records rather than acting as duplicate current profile
data.

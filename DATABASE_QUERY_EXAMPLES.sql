-- Sports Arena SQL evidence examples.
-- 1. SELECT all columns and rows from a meaningful application table.
-- Purpose: inspect all arena records stored in the database.
SELECT *
FROM arena_arena
ORDER BY id;

-- 2. WHERE: filter sports to only active records.
-- Purpose: demonstrate a condition-based search.
SELECT id, code, name, hourly_rate
FROM arena_sport
WHERE is_active = 1
ORDER BY name;

-- 3. ORDER BY and DISTINCT: list unique active sport names alphabetically.
-- Purpose: remove repeated values and sort the remaining results.
SELECT DISTINCT name AS active_sport
FROM arena_sport
WHERE is_active = 1
ORDER BY active_sport;

-- 4. Aggregate functions: calculate booking count and bill statistics.
-- Purpose: summarize the number and value of bookings.
SELECT
    COUNT(*) AS booking_count,
    COALESCE(SUM(total_amount), 0) AS total_revenue,
    ROUND(AVG(total_amount), 2) AS average_booking_amount,
    MIN(total_amount) AS minimum_booking_amount,
    MAX(total_amount) AS maximum_booking_amount
FROM arena_booking;

-- 5. GROUP BY: summarize booking count and revenue for every sport.
-- Purpose: compare booking activity by sport, including sports with no bookings.
SELECT
    s.name AS sport,
    COUNT(b.id) AS booking_count,
    COALESCE(SUM(b.total_amount), 0) AS total_revenue
FROM arena_sport AS s
LEFT JOIN arena_booking AS b ON b.sport_id = s.id
GROUP BY s.id, s.name
ORDER BY s.name;

-- 6. HAVING: show only sports that have at least one booking.
-- Purpose: filter grouped results after aggregation.
SELECT
    s.name AS sport,
    COUNT(b.id) AS booking_count,
    COALESCE(SUM(b.total_amount), 0) AS total_revenue
FROM arena_sport AS s
INNER JOIN arena_booking AS b ON b.sport_id = s.id
GROUP BY s.id, s.name
HAVING COUNT(b.id) >= 1
ORDER BY booking_count DESC, s.name;

-- 7. INNER JOIN: display bookings with their related sport.
-- Purpose: retrieve related records where both sides have a match.
SELECT
    b.id AS booking_id,
    b.name AS customer,
    s.name AS sport,
    b.date,
    b.total_amount
FROM arena_booking AS b
INNER JOIN arena_sport AS s ON s.id = b.sport_id
ORDER BY b.date DESC, b.id DESC;

-- 8. JOIN three tables: show each booking's sport and arena.
-- Purpose: follow foreign keys across Booking, Sport, and Arena.
SELECT
    b.id AS booking_id,
    b.name AS customer,
    s.name AS sport,
    a.name AS arena,
    b.date,
    b.total_amount
FROM arena_booking AS b
INNER JOIN arena_sport AS s ON s.id = b.sport_id
INNER JOIN arena_arena AS a ON a.id = s.arena_id
ORDER BY b.date DESC, b.id DESC;

-- 9. LEFT JOIN: identify sports that do not yet have any bookings.
-- Purpose: retain unmatched sports and find those with no related booking.
SELECT
    s.id AS sport_id,
    s.name AS sport_without_bookings
FROM arena_sport AS s
LEFT JOIN arena_booking AS b ON b.sport_id = s.id
WHERE b.id IS NULL
ORDER BY s.name;

-- 10. Subquery: find sports priced above the average hourly rate.
-- Purpose: compare each sport against a value calculated by a nested SELECT.
SELECT
    s.code,
    s.name,
    s.hourly_rate
FROM arena_sport AS s
WHERE s.hourly_rate > (
    SELECT AVG(s2.hourly_rate)
    FROM arena_sport AS s2
)
ORDER BY s.hourly_rate DESC;

-- 11. INSERT and verify: add a temporary arena and display the inserted row.
-- Purpose: demonstrate inserting a record and confirming it is stored.
-- Run this section on a disposable database copy; section 12 updates and deletes this row.
INSERT INTO arena_arena (name, is_active)
VALUES ('SQL Evidence Insert Demo', 1);
SELECT id, name, is_active
FROM arena_arena
WHERE name = 'SQL Evidence Insert Demo';

-- 12. UPDATE, DELETE, and verify: change a temporary arena, then remove it.
-- Purpose: demonstrate both modifications and confirm the deleted row is gone.
-- Run this section after section 11 on the same disposable database copy.
CREATE TEMP TABLE IF NOT EXISTS sql_evidence_q12_result (
    step TEXT NOT NULL,
    arena_name TEXT NOT NULL,
    is_active INTEGER
);
DELETE FROM temp.sql_evidence_q12_result;
UPDATE arena_arena
SET name = 'SQL Evidence Update Delete Demo - Updated',
    is_active = 0
WHERE name = 'SQL Evidence Insert Demo';
INSERT INTO temp.sql_evidence_q12_result (step, arena_name, is_active)
SELECT 'After UPDATE', name, is_active
FROM arena_arena
WHERE name = 'SQL Evidence Update Delete Demo - Updated';
DELETE FROM arena_arena
WHERE name = 'SQL Evidence Update Delete Demo - Updated';
INSERT INTO temp.sql_evidence_q12_result (step, arena_name, is_active)
SELECT 'After DELETE', 'No matching row found', NULL
WHERE NOT EXISTS (
    SELECT 1
    FROM arena_arena
    WHERE name IN (
        'SQL Evidence Insert Demo',
        'SQL Evidence Update Delete Demo - Updated'
    )
);
SELECT step, arena_name, is_active
FROM temp.sql_evidence_q12_result
ORDER BY CASE step
    WHEN 'After UPDATE' THEN 1
    ELSE 2
END;

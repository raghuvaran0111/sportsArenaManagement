from decimal import Decimal


MEMBERSHIP_DISCOUNT_PERCENT = Decimal('10')

MEMBERSHIP_FACILITIES_SECTIONS = [
    (
        "Exclusive Membership Benefits",
        [
            "- Free Sports Equipment: Complimentary access to rackets, balls, bats, and standard gear during your slot.",
            "- Free Lockers: Secure personal lockers included at no extra charge.",
            "- Free Showers: Clean shower and changing room access after every session.",
            "- 10% Discount: Automatic 10% discount on every arena booking bill.",
            "- Priority Add-ons: Access to Additional Requirements (Sports Equipment, Locker, Coach) when booking.",
            "- 30-Day Validity: Each approved membership is valid for 30 days (renewable anytime by re-applying).",
        ],
    ),
    (
        "How to Become a Member",
        [
            "1. Sign up and log in to your Sports Arena account.",
            "2. Open the Membership Application page and verify your auto-filled name, email, and phone number.",
            "3. Upload a clear image of your Aadhar card and submit your application.",
            "4. Once an administrator verifies and approves your application, you will receive a unique Membership ID.",
            "5. Select 'Yes' for membership and enter your unique Membership ID while booking to unlock all benefits and the 10% discount.",
        ],
    ),
]

ARENA_RULES_SECTIONS = [
    (
        "Basketball",
        [
            "- Players must wear non-marking basketball shoes.",
            "- Dunking or hanging on the basketball rim is prohibited unless specifically permitted by arena management.",
            "- Players must not deliberately kick or throw the ball outside the court.",
            "- Players must not sit, climb or place heavy objects on the basketball equipment.",
            "- The court must be vacated immediately after the allocated booking time.",
        ],
    ),
    (
        "Badminton",
        [
            "- Only non-marking badminton shoes are permitted.",
            "- Players must avoid walking across another court while a game is in progress.",
            "- Players must not touch or pull the badminton net.",
            "- Food and drinks must be kept away from the playing surface.",
        ],
    ),
    (
        "Football",
        [
            "- Players must wear appropriate football shoes suitable for the playing surface.",
            "- Players must not deliberately damage the turf or goalposts.",
            "- Players must not climb or hang on goalposts or nets.",
        ],
    ),
    (
        "Cricket",
        [
            "- Players must wear suitable sports shoes.",
            "- Batting helmets are strongly recommended, especially when using hard cricket balls.",
            "- Players must not swing bats outside the designated playing area.",
            "- Bowlers must bowl only towards the designated batting area.",
            "- Players must not damage the nets, stumps or other equipment.",
            "- No practice shots are allowed outside the designated cricket area.",
        ],
    ),
    (
        "Table Tennis",
        [
            "- Players must wear non-marking indoor sports shoes.",
            "- Only table tennis bats and balls should be used.",
            "- Players must not touch or move the table without permission.",
            "- Players must handle the net, paddles and table carefully.",
            "- Players must collect all balls after completing their game.",
        ],
    ),
]

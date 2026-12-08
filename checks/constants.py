"""All score weights and estimate formula constants in one place, per README section 4-5."""

SEARCH_TEMPLATES = [
    "tree removal near me",
    "tree trimming near me",
    "tree service near me",
    "emergency tree removal near me",
    "crane tree removal near me",
]

# Seed keywords summed for V (monthly search volume) in estimate.py.
# Placeholder list; replace with handoff/generator/data.py's seed list once that file arrives.
SEED_KEYWORDS = [
    "tree removal",
    "tree trimming",
    "tree pruning",
    "tree service",
    "arborist",
    "stump removal",
    "stump grinding",
    "emergency tree removal",
    "crane tree removal",
]

# --- Get Found /40 ---
MAPS_TOP3_PTS = 4
ORGANIC_PAGE1_PTS = 2
GET_FOUND_SEARCH_MAX = 30  # 5 searches * (4 + 2)
AI_OVERVIEW_2PLUS_PTS = 5
AI_OVERVIEW_1_PTS = 2
AI_OVERVIEW_NONE_PTS = 0
PROFILE_HOURS_ADDRESS_PTS = 5
GET_FOUND_MAX = GET_FOUND_SEARCH_MAX + AI_OVERVIEW_2PLUS_PTS + PROFILE_HOURS_ADDRESS_PTS  # 40

# --- Convert /30 ---
SITE_LOAD_PTS = 6
TAP_TO_CALL_PTS = 4
ESTIMATE_FORM_PTS = 4
ONLINE_BOOKING_PTS = 4
OPEN_24_7_PTS = 4
CRANE_EMERGENCY_PTS = 4
TRUST_DETAILS_PTS = 4
CONVERT_MAX = (
    SITE_LOAD_PTS
    + TAP_TO_CALL_PTS
    + ESTIMATE_FORM_PTS
    + ONLINE_BOOKING_PTS
    + OPEN_24_7_PTS
    + CRANE_EMERGENCY_PTS
    + TRUST_DETAILS_PTS
)  # 30

# --- Get Reviews /30 ---
REVIEW_PACE_STRONG_PTS = 15  # 4+ new reviews / month
REVIEW_PACE_WATCH_PTS = 8  # 1 to 3 / month
REVIEW_PACE_GAP_PTS = 0  # under 1 / month
REVIEW_PACE_STRONG_THRESHOLD = 4.0
REVIEW_PACE_WATCH_THRESHOLD = 1.0
OWNER_REPLY_PTS_EACH = 1
OWNER_REPLY_MAX = 10
RATING_THRESHOLD = 4.7
RATING_PTS = 5
GET_REVIEWS_MAX = REVIEW_PACE_STRONG_PTS + OWNER_REPLY_MAX + RATING_PTS  # 30

TOTAL_MAX = GET_FOUND_MAX + CONVERT_MAX + GET_REVIEWS_MAX  # 100

# --- 6-month estimate (README section 5) ---
MAP_CTR_SPOT3 = 0.119  # First Page Sage, Sept 2026
MONTHS_RANKED = 3  # months ranked inside the 6-month window
LEAD_RATE = 0.0733  # LocalIQ 2025
CLOSE_RATE = 0.653  # ArboStar 2026
AVG_JOB = 1600  # placeholder average job value
SHARE_CAUTIOUS = 0.5
SHARE_TARGET = 1.0

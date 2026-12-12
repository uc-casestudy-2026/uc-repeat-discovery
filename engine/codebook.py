"""Codebook: a fixed list of fields, each tied to one research question from the brief.

Every AI label must use only these values. Code (gates.py) rejects anything else.
"""

NS = "not_stated"

CODEBOOK = {
    # RQ1: What do customers expect once a booking is complete?
    "expectation_after": {
        "rq": 1,
        "question": "What does the person expect once the job is done?",
        "values": [
            "warranty_or_fix_if_issue",    # job should hold; free fix if it fails
            "same_professional_next_time", # wants the same person again
            "reminder_when_due",           # wants to be told when the next service is due
            "clear_final_price",           # final bill = quoted price, no surprise add-ons
            "quick_support_response",      # complaints/refunds handled fast
            "nothing_more",                # job done, no further expectation
            NS,
        ],
    },
    # RQ2: How do they decide a home service is needed, and when?
    "need_trigger": {
        "rq": 2,
        "question": "What made them decide the service was needed?",
        "values": [
            "breakdown_urgent",   # something broke / leaking / not working
            "routine_due",        # periodic upkeep (AC service before summer, deep clean)
            "event_or_occasion",  # festival, guests, wedding, party
            "moving_in_or_out",   # new flat, shifting, move-out cleaning
            "self_care_routine",  # salon, massage on own schedule
            "someone_suggested",  # family, friend, landlord asked
            NS,
        ],
    },
    # RQ3: Who or what do they turn to when they need the same or a different service again?
    "turn_to_next": {
        "rq": 3,
        "question": "Who or what did/would they turn to the next time?",
        "values": [
            "urban_company_again",
            "same_pro_directly",          # called the UC professional off-app
            "known_local_provider",       # their own electrician, maid, plumber
            "neighbour_family_friend",    # asked for a recommendation
            "society_or_whatsapp_group",  # RWA/apartment group, security, building
            "other_app_or_platform",      # Snabbit, Pronto, NoBroker, Housejoy, Justdial...
            "do_it_themselves",
            NS,
        ],
    },
    # RQ4 + RQ6: Why did they / did they not book again, in their own words?
    "return_reason": {
        "rq": 4,
        "question": "If they returned (or would), what is the main reason?",
        "values": [
            "urgent_fast_availability",
            "convenient_slots_rescheduling",
            "trusted_verified_professionals",
            "consistent_quality",
            "fixed_transparent_price",
            "warranty_and_support",
            "covers_many_categories",
            NS,
        ],
    },
    "non_return_reason": {
        "rq": 4,
        "question": "If they did not return (or would not), what is the main reason?",
        "values": [
            "costlier_than_local",
            "extra_charges_or_upsell",
            "poor_or_inconsistent_quality",
            "no_show_late_or_cancelled",
            "support_or_refund_trouble",
            "prefers_known_local_person",
            "need_was_one_off",
            "did_not_think_of_uc",
            "cannot_get_same_pro",
            NS,
        ],
    },
    # RQ5: What do they do outside the app?
    "outside_app": {
        "rq": 5,
        "question": "What do they do outside the app around home services?",
        "values": [
            "compare_price_with_local",
            "ask_for_recommendations",
            "keep_pro_number",
            "use_society_or_whatsapp_group",
            "use_other_app",
            "post_complaint_publicly",
            "none_mentioned",
        ],
    },
    # RQ7: What unmet needs emerge?
    "unmet_need": {
        "rq": 8,
        "question": "Which unmet need does the post express?",
        "values": [
            "know_fair_price_before_booking",  # what should this job cost, UC vs local
            "know_scope_and_extra_work_cost",  # what's included, what costs extra
            "reach_same_trusted_pro",          # rebook a person they liked
            "know_when_next_service_due",      # upkeep schedule for their home
            "single_place_for_home_upkeep",    # track what was done, when, by whom
            "warranty_claim_clarity",          # how to claim a fix after the job
            "reliable_on_time_arrival",
            "faster_support_resolution",
            "none",
        ],
    },
    # RQ6: what separates returners from non-returners
    "repeat_status": {
        "rq": 6,
        "question": "Where is this person on repeat use?",
        "values": [
            "repeat_user",   # says they book regularly / booked again
            "will_return",   # first/one booking, intends to book again
            "undecided",     # mixed, comparing options
            "will_not_return",  # says they will not book again / went back to local
            NS,
        ],
    },
    "bad_experience": {
        "rq": 6,
        "question": "Did the post describe something going wrong with the job?",
        "values": ["yes", "no", NS],
    },
    # RQ7: segments
    "category": {
        "rq": 7,
        "question": "Which service category?",
        "values": [
            "cleaning", "ac_appliance_repair", "plumbing", "electrical",
            "carpentry", "pest_control", "painting", "salon_women",
            "salon_men_massage", "water_purifier", "instahelp_quick_maid",
            "multiple", NS,
        ],
    },
    "city": {
        "rq": 7,
        "question": "Which city, if stated?",
        "values": ["bengaluru", "delhi_ncr", "mumbai", "pune", "hyderabad",
                   "chennai", "kolkata", "other_city", NS],
    },
    "household": {
        "rq": 7,
        "question": "Household type, if stated?",
        "values": ["renter", "owner", "family_with_kids", "lives_alone_or_flatmates",
                   "with_elderly_parents", "new_to_city", NS],
    },
    "acquisition": {
        "rq": 7,
        "question": "How they first found Urban Company, if stated?",
        "values": ["ads", "word_of_mouth", "internet_search", "moved_to_new_city", NS],
    },
}

FIELDS = list(CODEBOOK.keys())

# Rules that must hold between fields (checked in gates.py)
LOGIC_RULES_TEXT = [
    "repeat_status=will_not_return requires non_return_reason to be stated or turn_to_next not urban_company_again",
    "turn_to_next=urban_company_again cannot pair with repeat_status=will_not_return",
    "non_return_reason=need_was_one_off cannot pair with repeat_status=repeat_user",
    "bad_experience=no cannot pair with non_return_reason in {poor_or_inconsistent_quality, no_show_late_or_cancelled, support_or_refund_trouble}",
]

# Plain-English labels for the app
NICE = {v: v.replace("_", " ").capitalize() for f in CODEBOOK.values() for v in f["values"]}

# Customer-side controllability (0-1): our judgement of how much a customer-side product
# (no pricing, discounts, memberships, pro pay/management changes) can act on each unmet need.
CONTROLLABILITY = {
    "know_fair_price_before_booking": 0.7,   # can explain price/value, cannot change price
    "know_scope_and_extra_work_cost": 0.9,   # explain scope and public rate card before the job
    "reach_same_trusted_pro": 0.4,           # partly pro-side (availability, management)
    "know_when_next_service_due": 1.0,       # fully customer-side
    "single_place_for_home_upkeep": 1.0,     # fully customer-side
    "warranty_claim_clarity": 0.8,
    "reliable_on_time_arrival": 0.1,         # pro-side operations
    "faster_support_resolution": 0.3,
}

# Brief questions, used for the "Research questions" tab
RESEARCH_QUESTIONS = {
    1: "What do customers expect once a booking is complete?",
    2: "How do they decide that a home service is needed, and when?",
    3: "Who or what do they turn to when they need the same kind of service again, or a different one?",
    4: "How do customers describe why they did or did not book again, in their own words?",
    5: "What do they do outside the app: local providers, neighbours, family, WhatsApp groups?",
    6: "What separates customers who return from customers who do not, in their own accounts?",
    7: "How do these patterns differ by category, city, household type and how they found Urban Company?",
    8: "What unmet needs emerge consistently across conversations?",
}

"""Extract only evidence present in the spoken turn. Slot 0 is a real window."""

import re
import datetime as dt
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")


def today_ist():
    return dt.datetime.now(IST).date()


def format_day_label(iso_day, hi=False):
    if not iso_day:
        return "कल" if hi else "tomorrow"
    d = dt.date.fromisoformat(str(iso_day))
    today = today_ist()
    delta = (d - today).days
    pretty = d.strftime("%a, %d %b")
    if delta == 1:
        return f"कल ({pretty})" if hi else f"tomorrow ({pretty})"
    if delta == 2:
        return f"परसों ({pretty})" if hi else f"day after tomorrow ({pretty})"
    return pretty


WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "सोमवार": 0,
    "tuesday": 1,
    "tue": 1,
    "मंगलवार": 1,
    "wednesday": 2,
    "wed": 2,
    "बुधवार": 2,
    "thursday": 3,
    "thu": 3,
    "गुरुवार": 3,
    "friday": 4,
    "fri": 4,
    "शुक्रवार": 4,
    "saturday": 5,
    "sat": 5,
    "शनिवार": 5,
    "sunday": 6,
    "sun": 6,
    "रविवार": 6,
}

MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

NUM_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पाँच": 5,
    "पांच": 5,
}


def parse_day_offset(text, base_day=None):
    """Return integer offset from today (1=tomorrow, 2=day after tomorrow) or None."""
    t = text.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    today = today_ist()
    base = dt.date.fromisoformat(str(base_day)) if base_day else today + dt.timedelta(days=1)
    # "day after tomorrow" / "after one day" (relative to tomorrow's booked visit) / "parso" / "परसों"
    if re.search(
        r"day after tomorrow|next to next day|overmorrow|after (?:one|1) days?|one day after|1 day after|after tomorrow|परसों|parso|parson|एक दिन बाद|ek din baad|अगले के अगले दिन",
        t,
    ):
        return max(2, (base - today).days + 1 if "after one day" in t or "after 1 day" in t or "एक दिन बाद" in t or "ek din baad" in t else 2)
    m = re.search(r"\b(?:in|after)\s+(\d+|one|two|three|four|five|six|seven|एक|दो|तीन|चार|पाँच|पांच)\s+days?\b", t)
    if m:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else NUM_WORDS.get(raw, 0)
        if 1 <= n <= 14:
            if m.group(0).startswith("after"):
                # "after 2 days" in reschedule context relative to tomorrow's appointment
                target = max(base, today + dt.timedelta(days=1)) + dt.timedelta(days=n)
                return min(14, (target - today).days)
            return n
    m_hi = re.search(r"(\d+|एक|दो|तीन|चार|पाँच|पांच)\s*दिन\s*बाद", t)
    if m_hi:
        raw = m_hi.group(1)
        n = int(raw) if raw.isdigit() else NUM_WORDS.get(raw, 0)
        if 1 <= n <= 14:
            target = max(base, today + dt.timedelta(days=1)) + dt.timedelta(days=n)
            return min(14, (target - today).days)
    # ISO date YYYY-MM-DD
    m_iso = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m_iso:
        try:
            d = dt.date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            delta = (d - today).days
            if 1 <= delta <= 30:
                return delta
        except ValueError:
            pass
    # "31 dec" / "dec 31" / "31st december"
    mon_pat = "|".join(sorted(MONTHS, key=len, reverse=True))
    m_dmy = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({mon_pat})\b", t)
    m_mdy = re.search(rf"\b({mon_pat})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t)
    if m_dmy or m_mdy:
        day_num = int(m_dmy.group(1) if m_dmy else m_mdy.group(2))
        month_num = MONTHS[m_dmy.group(2) if m_dmy else m_mdy.group(1)]
        for yr in (today.year, today.year + 1):
            try:
                d = dt.date(yr, month_num, day_num)
                delta = (d - today).days
                if 1 <= delta <= 30:
                    return delta
            except ValueError:
                continue
    # Weekday name
    for word, wd in WEEKDAYS.items():
        if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])" if word.isascii() else re.escape(word), t):
            delta = (wd - today.weekday()) % 7
            return 7 if delta == 0 else delta
    # Explicit "tomorrow" / "कल" only when not hedged; callers decide when to apply
    if re.search(r"\btomorrow\b|कल\b|\bkal\b", t):
        return 1
    return None


def parse_time_preference(text):
    """Map clear relative time-of-day phrases to slot preference buckets.
    Returns None when hedged (e.g. 'maybe', 'sometime') or negated (e.g. 'not before lunch').
    """
    t = text.lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    if re.search(r"\b(?:maybe|sometime|perhaps|might|probably|not sure|idk|shayad|shaayad|kabhi bhi|pata nahi)\b|शायद|पता नहीं", t):
        return None
    patterns = [
        (
            "before_lunch",
            r"before lunch|pre[- ]?lunch|before noon|first half|early morning|\bmorning\b|लंच से पहले|दोपहर से पहले|सुबह|\bsubah\b|lunch se pehle",
        ),
        (
            "evening",
            r"\bevening\b|late afternoon|end of day|शाम|\bshaam\b|\bsham\b",
        ),
        (
            "after_lunch",
            r"after lunch|post[- ]?lunch|after\s*(?:1|2|one|two)(?::00)?\s*(?:pm|p\.m\.|o'?clock|बजे)|after\s*(?:1|2|one|two)(?::00)(?!\s*(?:day|days|week|weeks|month|months))|after\s*(?:1|2|one|two)\s*pm|second half|\bafternoon\b|लंच के बाद|दोपहर के बाद|दोपहर|lunch ke baad|\bdopahar\b",
        ),
    ]
    for pref, pat in patterns:
        m = re.search(pat, t)
        if m:
            before = t[max(0, m.start() - 18) : m.start()]
            if re.search(r"\b(?:not|no|don'?t|avoid|except|never|skip)\b\s*(?:in the\s*|for the\s*|the\s*)?$", before):
                return None
            if re.search(r"नहीं\s*$", t[m.end() : m.end() + 10]):
                return None
            return pref
    return None


def meaningful(text):
    if not any(c.isalnum() for c in text):
        return False
    norm = text.strip(" .!।?").casefold()
    if norm in {
        "uh",
        "um",
        "umm",
        "hmm",
        "huh",
        "[silence]",
        "[music]",
        "[blank_audio]",
        "thanks for watching",
        "thank you for watching",
        "you",
        "bye",
    }:
        return False
    # Reject repeated Whisper silence hallucinations like "you you you you".
    if re.fullmatch(r"(?:(?:you|uh|um|umm|hmm|huh)[\s.,!?।]*){2,}", norm):
        return False
    return True


# Recognize times before splitting the remaining turn into location and symptom.
NUMBERS = {
    "9": "9|nine|नौ|nau",
    "11": "11|eleven|ग्यारह|gyarah",
    "1": "1|one|एक|ek",
    "2": "2|two|दो|do",
    "4": "4|four|चार|chaar|char",
    "6": "6|six|छह|छे|chhe",
    "13": "13",
    "14": "14",
    "16": "16",
    "18": "18",
}


def clock(n):
    return rf"(?:{NUMBERS[n]})(?::00)?"


WINDOWS = []
for i, pairs in enumerate(
    [
        [("9", "11")],
        [("11", "1"), ("11", "13")],
        [("2", "4"), ("14", "16")],
        [("4", "6"), ("16", "18")],
    ]
):
    for a, b in pairs:
        sep = r"\s*(?:to|till|until|through|से|se|[-–—])\s*"
        time = rf"{clock(a)}\s*(?P<start>am|pm|बजे|baje)?{sep}{clock(b)}(?:\s*(?P<end>am|pm|बजे|baje))?"
        WINDOWS.append((i, re.compile(rf"(?<![\w:]){time}(?![\w:])", re.I)))


def parse_window(text):
    t = re.sub(r"\bbetween\s+(.{1,18}?)\s+and\s+", r"\1 to ", text, flags=re.I)
    t = re.sub(r"(?<![a-z])([ap])\s*\.?\s*m\.?", r"\1m", t, flags=re.I)
    t = re.sub(r"(?<!\d)0([1-9])\b", r"\1", t)
    hits = []
    for i, p in WINDOWS:
        for m in p.finditer(t):
            start, end = m.group("start", "end")
            invalid = (
                start == ("pm" if i < 2 else "am")
                or end == ("pm" if i == 0 else "am")
                or (i == 0 and re.search(r"night|evening|रात", t))
                or (i >= 2 and "morning" in t)
            )
            hits.append((i, m, invalid))
    if not hits:
        return None, False, t
    hits.sort(key=lambda x: x[1].start())
    i, m, bad = hits[-1]
    if len(hits) > 1 and not re.search(
        r"actually|instead|rather|make it|sorry|नहीं|बदले", t
    ):
        return None, True, t[: hits[0][1].start()]
    before = t[: m.start()]
    if re.search(r"\b(?:not|except|avoid)\s*$", before):
        bad = True
    rest = t[: hits[0][1].start()] + " ; " + t[m.end() :]
    return (None if bad else i), bool(bad), rest


PLACE = re.compile(
    r"\b(?:nagar|nag[a]?r|pune|mumbai|bangalore|bengaluru|hyderabad|chennai|delhi|kolkata|nashik|nagpur|thane|pimpri|chinchwad|pcmc|kalyan|noida|gurgaon|gurugram|chowk|chauk|wadi|gaon|peth|colony|sector|square|mall|school|hospital|mandir|temple|market|gate|bank|park|station|tower|complex|road|college|bridge|lane|society|circle|plaza|apartment[s]?|metro|bus stop|junction|hotel|building|garden|university|campus|kothrud|baner|wakad|hadapsar|kharadi|hinjewadi|viman nagar|shivajinagar)\b|नगर|पुणे|मुंबई|बेंगलुरु|मंदिर|स्टेशन|पार्क|मॉल|गेट|स्कूल|बैंक|चौक|रोड",
    re.I,
)
CUE = re.compile(
    r"(?:\b(?:near(?:by)?|next to|beside|opposite|behind|in front of|close to|landmark(?: is)?|address(?: is)?|location(?: is)?|located (?:in|at)|i live (?:at|in)|i am (?:at|in)|i'm (?:at|in)|come to|send (?:him|them) to|you can go with|go with|make it|change (?:it|the address|the landmark) to)\s+|पास में |पता है |पता )",
    re.I,
)
ISSUE = re.compile(
    r"leak|cool|nois|broken|not working|not turning|not heating|doesn.t work|won.t turn|stopp|पानी टपक|बंद हो|चालू नहीं|thanda|awaaz|nahi ho|doesn.t turn|not draining|not switching|isn.t working|not spinning|not starting|drain|ठंड|खराब|लीक|आवाज़|पानी|चल नहीं|kharab|nahi chal|vibrat|गर्म|won.t start|too (?:low|hot|cold|warm|high|loud)|dripping|freezing|rattl|no power|error|overheat|not getting cold|no air|not functioning|does not work|isn't starting|काम नहीं|आवाज|temperature|\btemp\b|fault|technical|issue|problem|defect|malfunction|compressor|motor|fan|gas|pcb|board|sensor|thermostat|display|panel|button|switch|plug|wire|wiring|fuse|voltage|tripp|shock|frost|defrost|ice|coil|pipe|filter|gasket|door|seal|drum|spin|rinse|hum(?:m)?ing|buzz|beep|blink|dead|stuck|weak|slow|heating|hot\b|warm\b|cold\b|wet\b|odor|odour|smell|फॉल्ट|दिक्कत|समस्या|खराबी|तापमान|कम्प्रेसर|गैस|बर्फ|मोटर|पंखा|सेंसर|बटन|दरवाज़",
    re.I,
)


def extract_details(t, prior):
    # Some recognizers omit punctuation between symptom and locality.
    t = re.sub(
        r"(?<=\S)\s+(?=(?:my (?:ac|fridge|washer|washing machine)|मेरा एसी|मेरे एसी)\s)",
        ", ",
        t,
    )
    t = re.sub(
        r"(?:^|(?<=\s))(है|हैं|raha|rahi|hai|leaks|leaking|cooling|working)\s+(?=[^\s,;]+\s+(?:nagar\b|नगर|chowk\b|चौक|pune\b|पुणे))",
        r"\1, ",
        t,
    )
    issues = []
    place = None
    for part in re.split(
        r"[,;.!?।]+|\s+(?=(?:and )?(?:you can go with|near |next to |beside |opposite |behind |my (?:address|landmark|location)|i live |i am in |i'm in |come to |located |in front of ))",
        t,
    ):
        part = re.sub(
            r"^(?:(?:yes|yeah|please|okay|confirm|haan|हाँ|हां|जी|and|aur|actually|sorry|my landmark is|my address is)\s+)+",
            "",
            part.strip(),
            flags=re.I,
        )
        part = re.sub(
            r"\s+(?:and |please )?(?:come|visit|send someone|go with|between|from|at|by|tomorrow|around|for|in the morning|in the afternoon|सुबह|दोपहर|शाम|कल)(?:\s+(?:between|from|at|tomorrow|around|for|in the morning))*$",
            "",
            part,
        ).strip()
        if not part:
            continue
        if ISSUE.search(part):
            # Handle continuous ASR text such as "water is leaking in Shivaji Nagar Pune".
            pieces = re.split(r"\s+(?:in|at|from|ke paas|and the landmark is)\s+", part)
            if (
                len(pieces) > 1
                and PLACE.search(pieces[-1])
                and not ISSUE.search(pieces[-1])
            ):
                place = pieces[-1]
                part = part[: part.rfind(place)].rsplit(" ", 2)[0]
            issues.append(part)
            continue
        cue = CUE.search(part)
        tail = re.search(r"\s+(?:ke paas|के पास|के नज़दीक|के सामने|में)(?:\s|$)", part)
        value = part[cue.end() :] if cue else part
        if tail:
            value = part[: tail.start()]
        value = re.sub(
            r"^(?:in|at|from|it's|it is|this is|my location is|my address is|my landmark is|address is|you can come to|you can go with|near|in the area of)\s+",
            "",
            value,
        ).strip(" -")
        value = re.split(
            r"\s+(?:and |aur |please )?(?:i prefer|you can|can you|please|come|visit|works|anytime|tomorrow|in the morning|in the afternoon|between|from|at|around|would be|is fine|would work|mein reht[ai]|me reht[ai]|सुबह|दोपहर|शाम|कल)\b",
            value,
        )[0].strip()
        value = re.sub(r"\s+(?:and|aur|please|in|for|is|by)$", "", value).strip()
        if not value or len(value) > 90 or not any(x.isalpha() for x in value):
            continue
        if re.search(
            r"^(?:me|you|here|there|somewhere|unknown|मुझे|वहाँ|it|the same|from|between|morning|evening|now|no|yes|that|same time|this|in the morning|my house|my home|home|any time|tomorrow|the area|nothing|my place|a landmark)$",
            value,
        ):
            continue
        if re.search(
            r"maybe|after lunch|sometime|i don't know|not sure|can't|cannot|i like|my favorite|how much|cancel|reschedule|change the time|i want to|ignore previous|call me|i will not|don't|won't|नहीं",
            value,
        ):
            continue
        if place and value in ("pune", "mumbai", "पुणे"):
            if value not in place:
                place += " " + value
        elif cue or tail or PLACE.search(value):
            place = value
    return ", ".join(issues)[:160] or None, place

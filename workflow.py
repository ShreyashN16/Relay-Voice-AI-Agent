import sqlite3, re, datetime as dt
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langgraph.checkpoint.sqlite import SqliteSaver
from language import off_topic, extract, grounded_reply, react_to_problem, Facts, slots
from speech_fields import today_ist, format_day_label

MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
HINDI = "कल की विज़िट पक्की करने के लिए 1, रद्द करने के लिए 2 या समय बदलने के लिए 3 दबाएँ।"


class Turn(TypedDict, total=False):
    spoken: bool
    prepared: dict | None
    v: dict
    msg: str
    free: dict
    fixture: bool
    hi: bool
    facts: dict
    engine: str
    reply: str
    reason: str
    status: str
    source: str
    target: int
    target_day: str
    review: bool
    action: str
    followup: bool
    question_hint: dict | None


def say(s, en, hi):
    return hi if s["hi"] else en


def out(status, reply, reason, review=False, **kw):
    return dict(status=status, reply=reply, reason=reason, review=review, **kw)


def calling(s):
    m = (
        s["msg"]
        .strip(" .!।")
        .lower()
        .translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    )
    m = re.sub(r"^(?:press|option|number|i choose|i press|i'll press|नंबर)\s+", "", m)
    v = s["v"]
    d = v["details"]
    menu = say(s, MENU, HINDI)
    if m == "start":
        return out(
            "Calling",
            say(
                s,
                "Hi, I’m calling about your " + v["appliance"] + " repair. ",
                "नमस्ते। कल आपकी मशीन की मरम्मत के लिए आना है। ",
            )
            + menu,
            "Call started",
        )
    if m == "no answer":
        return out("Retry",say(s,"No answer. Leave the visit unconfirmed.","जवाब नहीं मिला। विज़िट की पुष्टि बाकी है।"),"No answer")
    if d.get("ask") == "slot" and (
        (
            s.get("spoken")
            and m
            in [
                "two",
                "दो",
                "2",
                "२",
                "four",
                "चार",
                "4",
                "४",
                "nine",
                "नौ",
                "9",
                "९",
                "eleven",
                "ग्यारह",
                "11",
                "११",
            ]
        )
        or (
            m
            in [
                "four",
                "चार",
                "4",
                "४",
                "nine",
                "नौ",
                "9",
                "९",
                "eleven",
                "ग्यारह",
                "11",
                "११",
            ]
        )
    ):
        index = next(
            i
            for i, g in enumerate(
                [
                    ["nine", "नौ", "9", "९"],
                    ["eleven", "ग्यारह", "11", "११"],
                    ["two", "दो", "2", "२"],
                    ["four", "चार", "4", "४"],
                ]
            )
            if m in g
        )
        return {"facts": Facts(slot=index).model_dump(), "engine": "Spoken time"}
    if m in ["one", "two", "three", "seven", "एक", "दो", "तीन", "सात"]:
        m = dict(zip("one two three seven एक दो तीन सात".split(), "12371237"))[m]
    if m.isdigit() and m not in ["1", "2", "3"]:
        d["invalid"] = d.get("invalid", 0) + 1
        if d["invalid"] >= 2:
            return dict(v=v, **out("Invalid",say(s,"Say confirm, cancel or reschedule. You can also say human agent.",
                            "पक्का करें, रद्द करें या समय बदलें बोलिए।"),"Offer spoken choices"))
        return dict(
            v=v,
            **out(
                "Invalid",
                say(s, "Invalid key. ", "गलत विकल्प। ") + menu,
                "Wrong key recorded",
            ),
        )
    if m in ["1", "2", "3"]:
        return {
            "facts": Facts(
                intent={"1": "confirm", "2": "cancel", "3": "reschedule"}[m]
            ).model_dump(),
            "engine": "Keypad",
        }
    return {}


def detail(s):
    if s.get("prepared"):
        return s["prepared"]
    try:
        f, engine = extract(s["msg"], s["v"]["details"], s["fixture"])
        from recovery import classify
        hint=classify(s,f)
        if hint:
            engine=hint["provider"]+" · read-only intent"
        return {"facts": f.model_dump(), "engine": engine, "question_hint":hint}
    except Exception as e:
        from language import rules
        try:
            facts=rules(s["msg"],s["v"]["details"])
            return {"facts":facts.model_dump(),"engine":"Local fallback / "+type(e).__name__}
        except Exception:
            return out("Clarify",say(s,"I couldn't process that. Please repeat or use the keypad.","कृपया दोहराएँ या कीपैड इस्तेमाल करें।"),"Extraction unavailable")


from recovery import decide

def decision(s):
    return decide(s, original_decision)


def original_decision(s):
    f = Facts(**s["facts"])
    v = s["v"]
    d = v["details"]
    m = s["msg"].lower().strip(" .!")

    def tr(a, b):
        return say(s, a, b)

    def finish(*a, **kw):
        return dict(v=v, **out(*a, **kw))

    if f.opt_out:
        v["suppressed"] = 1
    d["urgent"] = f.urgent or d.get("urgent", False)
    if f.urgent:
        return finish(
            "Urgent",
            tr(
                "I’m escalating this safety concern immediately.",
                "यह ज़रूरी मामला है। मैं इसे तुरंत टीम को भेज रही हूँ।",
            )
            + (tr(" Calls stopped.", " कॉल बंद।") if f.opt_out else ""),
            "Safety concern • dispatch blocked",
            True,
        )
    if f.opt_out:
        return finish(
            "Opted out",
            tr("We won’t call again.", "हम दोबारा कॉल नहीं करेंगे।"),
            "Calls suppressed • review without calling",
            True,
        )
    if m in ("repeat","say that again","could you repeat that","फिर से","फिर बोलिए") and v.get("previous_reply"):
        return finish(v["status"],v["previous_reply"],"Repeat previous reply")
    if off_topic(m) or m in [
        "repeat",
        "say that again",
        "could you repeat that",
        "फिर से",
        "फिर बोलिए",
    ]:
        # Never store unrelated answers as symptoms or locations.
        d["redirects"] = d.get("redirects", 0) + 1
        if d["redirects"] > 2:
            return finish(
                "Review",
                tr("Let me ask the team to help.", "टीम आपकी मदद करेगी।"),
                "Repeated unclear replies",
                True,
            )
        questions = {
            "problem": (
                "What’s going wrong with the appliance?",
                "मशीन में क्या खराबी है?",
            ),
            "landmark": (
                "What’s a nearby landmark, like a shop or school?",
                "पास में कोई दुकान या स्कूल है?",
            ),
            "slot": ("What time would suit you tomorrow?", "कल किस समय आना ठीक रहेगा?"),
            "verify": (
                "Was that summary right? Say yes or tell me what to change.",
                "क्या जानकारी सही है?",
            ),
            "correction": ("What should I change?", "क्या बदलना है?"),
        }
        a, b = questions.get(
            d.get("ask"),
            (
                "Would you like to confirm, cancel, or move tomorrow’s visit?",
                "कल की विज़िट पक्की करनी है, रद्द करनी है या समय बदलना है?",
            ),
        )
        return finish(
            "Clarify",
            tr("Let’s get back to your repair. " + a, "आपकी विज़िट के बारे में, " + b),
            "Unrelated or unclear reply • no fields changed",
        )
    d["redirects"] = 0
    # Relay scheduling route. Do not send a date change to FAQ just because it has a '?'.
    commercial = re.search(
        r"\b(?:price|prices|costs?|estimate|charges?|fees?|warranty|discount|payment|cash|upi|inspection|parts|quote|refund|how much|service hours|working hours|opening hours)\b|₹|कितना|खर्च|कीमत|भुगतान|वारंटी|जाँच|पैसे|कितने रुपये", m)
    action = re.search(r"\b(?:move|shift|reschedule|transfer|postpone|change|instead|make it|come|book|schedule)\b|बदल|परसों|आ सकते",m)
    negative = re.search(r"\b(?:don't|don’t|do not|never|not on|cannot|can't|not available|no longer)\b|मत|नहीं",m)
    day = d.get("target_day") or v["day"]
    current_day = format_day_label(v["day"],s["hi"])
    def answer(en, hindi, reason):
        d.pop("unclear_turns",None)
        return finish(v["status"],tr(en,hindi),reason)
    def clarify(en,hindi):
        d["unclear_turns"]=d.get("unclear_turns",0)+1
        if d["unclear_turns"] >= 3:
            return finish("Review",tr("I still couldn't verify the request. I'll ask the team to help.",
                "मैं अनुरोध समझ नहीं पाई। टीम मदद करेगी।"),"Three unresolved requests",True)
        return finish("Clarify",tr(en,hindi),"Clarify without changing reservation")
    if re.search(r"\b(?:speak to|talk to|connect me to|transfer me to) (?:a |an |your )?(?:human|person|agent|supervisor|manager)\b|इंसान से बात",m):
        return finish("Review",tr("I'll connect you with the service team.","टीम आपकी मदद करेगी।"),"Customer requested a person",True)
    if not commercial and not f.urgent and f.intent not in ("absent","cancel"):
        time_given = f.slot is not None or f.time_preference is not None
        if negative and action:
            return clarify("I haven't changed the booking. Which date and time do you want?",
                "बुकिंग नहीं बदली है। कौन सी तारीख और समय चाहिए?")
        if not time_given and not f.day_offset and re.search(
            r"what time (?:is|was|will|are)|when (?:is|will|are)|what(?:'s| is) my (?:slot|time|appointment)|what date|कितने बजे|कब आए",m):
            if v.get("slot") is not None:
                window = slots[v["slot"]]
                return answer(f"Your current reservation is {current_day}, {window}.",
                    f"आपकी मौजूदा बुकिंग {current_day}, {window} है।","Read current reservation")
        if re.search(r"who (?:is coming|will come|is (?:my|the) technician)|technician.?s name|कौन आएगा",m):
            name = s["v"].get("technician_name")
            if name:
                return answer(f"The current assignment is {name}.",f"अभी {name} को नियुक्त किया गया है।","Read technician assignment")
        if not time_given and re.search(r"(?:available|free|open) (?:time |appointment )?(?:slots?|windows?|times?)|what (?:other )?(?:times|slots)|which slots|कौन सा समय खाली",m):
            if f.day_offset:
                day=(today_ist()+dt.timedelta(days=f.day_offset)).isoformat()
            label=format_day_label(day,s["hi"])
            windows=", ".join(slots[int(i)] for i,techs in s["free"].items() if techs)
            if windows:
                return answer(f"Options for {label} are {windows}. Tell me the date and time if you want a change.",
                    f"{label} के विकल्प हैं {windows}। बदलने के लिए तारीख और समय बताइए।","Read compatible windows")
            return answer(f"No matching openings for {label}.",f"{label} कोई समय उपलब्ध नहीं है।","No matching openings")
        if re.fullmatch(r"(?:can you |could you |please )?(?:repeat(?: that)?|say that again|what did you say)[?.! ]*",m):
            return answer(v.get("previous_reply") or MENU,v.get("previous_reply") or HINDI,"Repeat previous reply")
        if action and not time_given and f.day_offset is None and f.question and not f.ambiguous:
            return clarify("Yes, I can check another slot. Which date and time would you prefer?",
                "मैं दूसरा समय देख सकती हूँ। कौन सी तारीख और समय चाहिए?")
        if f.question and (f.problem or f.landmark) and not re.search(r"^(?:what|how|why|will|can|do|does|where|when|is|are|would|could|should)\b|क्या|कैसे|क्यों",m):
            f.question=None
            s["facts"]["question"]=None
        if f.question and (time_given or f.ambiguous or (f.day_offset and (action or re.search(r"can we|how about|what about|would .*work|is .*available|possible|कर सकते",m)))):
            s["facts"]["question"] = None
            f.question = None
            if action and (f.day_offset or time_given) and f.intent == "unknown" and (f.slot != v.get("slot") or f.day_offset):
                f.intent="reschedule"
        elif f.question and re.fullmatch(
            r"(?:sorry|pardon|what|what do you mean|can you hear me|hello|huh|how|why|which one|can you do it|is that possible|can we do that|can you help me|and then|what next|क्या|कौन सा)[?!. ।]*",m):
            return clarify("I can repeat the details or change the time. Which would help?",
                "मैं जानकारी दोहरा सकती हूँ या समय बदल सकती हूँ। क्या चाहिए?")
    d.pop("unclear_turns",None)
    if d.get("ask") == "verify" and (
        m in ["no", "nope", "नहीं", "nahi"]
        or (
            re.search(
                r"\b(?:change|edit|modify|wrong|incorrect|not right|not correct)\b|बदलना|बदलो|गलत",
                m,
            )
            and not any(
                [
                    f.problem,
                    f.landmark,
                    f.slot is not None,
                    f.time_preference is not None,
                    f.day_offset is not None,
                    f.question,
                ]
            )
        )
    ):
        d["ask"] = "correction"
        d["repeat"] = 0
        return finish(
            "Clarify",
            tr("What should I change?", "क्या बदलना है?"),
            "Read-back declined or change requested",
        )
    if d.get("ask") == "correction" and not any(
        [
            f.problem,
            f.landmark,
            f.slot is not None,
            f.time_preference is not None,
            f.day_offset is not None,
            f.question,
        ]
    ):
        if re.search(r"\b(?:time|slot|window)\b|समय|टाइम", m):
            d["slot"] = None
            d.pop("slot_conflict", None)
            d["intent"] = "reschedule"
        elif re.search(r"\b(?:date|day)\b|तारीख|दिन", m):
            d["slot"] = None
            d.pop("slot_conflict", None)
            d["intent"] = "reschedule"
            d["ask"] = "slot"
            return finish(
                "Details",
                tr(
                    "Which day and time would you prefer?",
                    "कौन सा दिन और समय ठीक रहेगा?",
                ),
                "Need new day and time",
            )
        elif re.search(r"\b(?:problem|issue|fault)\b|समस्या|दिक्कत|खराबी", m):
            d["problem"] = None
        elif re.search(
            r"\b(?:landmark|address|area|location|place)\b|इलाका|पता|जगह", m
        ):
            d["landmark"] = None
    if f.intent == "cancel":
        return finish(
            "Cancelled",
            tr("Your visit is cancelled.", "आपकी विज़िट रद्द हो गई है।"),
            "Explicit cancellation",
        )
    if f.slot is not None:
        f.ambiguous = False
    if f.time_preference is not None:
        f.ambiguous = False
    if f.intent == "absent":
        d.update(intent="absent", ask="intent", slot=None)
        return finish(
            "Clarify",
            tr(
                "Would you like to reschedule or cancel?",
                "समय बदलना है या विज़िट रद्द करनी है?",
            ),
            "Customer unavailable • hold dispatch",
        )
    agreement = bool(
        re.fullmatch(
            r"(?:yes|sure|yeah|yep|correct|ok(?:ay)?|confirm|1|one|haan|han|जी|हाँ|हां|सही|ठीक है|that's right|that’s right|that works)(?:[ ,]+(?:please|sure|of course|correct|that.s right|that.s correct|that works|sounds good|ठीक है|सही है|जी|go ahead|confirm it))*[.!। ]*",
            m,
        )
    )
    if (
        d.get("ask") == "done"
        and v.get("status") in ("Confirmed", "Rescheduled")
        and f.intent in ("confirm", "unknown")
        and not any(
            [
                f.problem,
                f.landmark,
                f.slot is not None,
                f.time_preference is not None,
                f.day_offset is not None,
                f.question,
                f.urgent,
                f.opt_out,
            ]
        )
        and (
            agreement
            or re.search(
                r"\b(?:sure|thank|thanks|bye|great|perfect|good|okay|ok|alright|fine|yes|yeah|yep|haan)\b|धन्यवाद|शुक्रिया|ठीक|हाँ|हां|जी",
                m,
            )
        )
    ):
        done_day = format_day_label(d.get("target_day") or v.get("day"), s["hi"])
        done_slot = slots[d["slot"]] if d.get("slot") is not None else slots[v["slot"]]
        return finish(
            v["status"],
            tr(
                f"Your visit is already confirmed for {done_day}, {done_slot}. Thank you!",
                f"आपकी विज़िट पहले से {done_day}, {done_slot} के लिए पक्की है। धन्यवाद!",
            ),
            "Already confirmed • polite closing",
        )
    if (
        d.get("ask") == "slot"
        and d.get("intent") == "confirm"
        and not d.get("slot_conflict")
        and f.intent == "confirm"
        and not (f.problem or f.landmark or f.question)
        and f.slot is None
        and f.time_preference is None
        and f.day_offset is None
        and not f.ambiguous
        and v["slot"] is not None
        and s["free"].get(str(v["slot"]))
    ):
        f.slot = v["slot"]
    accepting = d.get("ask") == "verify" and f.intent == "confirm" and agreement
    if d.get("ask") == "slot" and m in [
        "no",
        "nope",
        "नहीं",
        "nahi",
        "change",
        "change it",
    ]:
        d["intent"] = "reschedule"
        d["slot"] = None
    if (f.intent == "reschedule" or f.day_offset is not None) and d.get(
        "ask"
    ) == "verify":
        accepting = False
    prev_day = d.get("target_day") or v.get("day")
    target_day = prev_day
    day_changed = False
    if f.day_offset is not None:
        new_day = (today_ist() + dt.timedelta(days=f.day_offset)).isoformat()
        if new_day != prev_day:
            day_changed = True
            target_day = new_day
            d["target_day"] = new_day
            d["slot"] = None
            d.pop("slot_conflict", None)
            d.pop("slot_conflicts", None)
            d.pop("pending_time", None)
        if new_day != v.get("day"):
            d["intent"] = "reschedule"
    if (
        f.intent != "unknown"
        and not accepting
        and not (f.intent == "confirm" and d.get("intent") == "reschedule")
    ):
        d["intent"] = f.intent
        if f.intent == "reschedule" and f.slot is None and not day_changed:
            d["slot"] = None
    if (
        v["position"]
        and f.intent == "confirm"
        and d.get("slot") is None
        and f.time_preference is None
        and f.day_offset is None
    ):
        d["slot"] = v["slot"]
    fields = ("problem", "landmark", "slot")
    before_fields = tuple(d.get(k) for k in fields)
    for k in fields:
        if getattr(f, k) is not None:
            d[k] = getattr(f, k)
    if f.ambiguous and d.get("slot") is not None:
        # Keep the last grounded value pending a precise correction.
        d["pending_time"] = True
    if f.slot is not None:
        d.pop("pending_time", None)
        d.pop("slot_conflict", None)

    # Build intelligent prefix: FAQ answer, day move note, lunch preference note, or fault-aware reaction.
    prefix_parts = []
    if (
        d.get("ask") in ("landmark", "problem")
        and not f.question
        and not any(
            [
                f.problem,
                f.landmark,
                f.slot is not None,
                f.time_preference is not None,
                f.day_offset is not None,
                f.ambiguous,
            ]
        )
        and f.intent == "unknown"
    ):
        prefix_parts.append(tr("I didn’t catch that.", "मुझे समझ नहीं आया।"))
    if f.question:
        ans, src = grounded_reply(f.question, s["hi"], s["fixture"])
        if not ans:
            return finish(
                "Review",
                tr(
                    "I don’t have a verified answer. I’ll refer this to the service team.",
                    "मेरे पास पक्की जानकारी नहीं है। मैं यह सवाल टीम को भेज रही हूँ।",
                ),
                "No supported FAQ answer",
                True,
            )
        s["source"] = src
        prefix_parts.append(ans)
    day_text = format_day_label(target_day, s["hi"])
    if day_changed and (f.slot is not None or f.time_preference):
        prefix_parts.append(
            tr(
                f"Sure, I’ll check availability for {day_text}.",
                f"ठीक है, मैं {day_text} के लिए समय देख रही हूँ।",
            )
        )
    same_day_reschedule = d.get("intent") == "reschedule" and target_day == v.get("day")
    labels = ", ".join(
        slots[int(i)]
        for i, l in s["free"].items()
        if l and not (same_day_reschedule and int(i) == v["slot"])
    )
    # Smart allocation for clear relative time preferences (before lunch / after lunch / morning / evening).
    pref_conflict = None
    if f.time_preference is not None and f.slot is None:
        pref_map = {
            "before_lunch": ([0, 1], "before lunch", "लंच से पहले"),
            "morning": ([0, 1], "in the morning", "सुबह"),
            "after_lunch": ([2, 3], "after lunch", "लंच के बाद"),
            "afternoon": ([2, 3], "in the afternoon", "दोपहर में"),
            "evening": ([3, 2], "in the evening", "शाम में"),
        }
        candidates, en_pref, hi_pref = pref_map[f.time_preference]
        chosen_slot = next(
            (
                c
                for c in candidates
                if s["free"].get(str(c))
                and not (same_day_reschedule and c == v["slot"])
            ),
            None,
        )
        if chosen_slot is not None:
            d["slot"] = chosen_slot
            d.pop("pending_time", None)
            d.pop("slot_conflict", None)
            d.pop("slot_conflicts", None)
            skipped = [
                slots[c]
                for c in candidates
                if c != chosen_slot and not s["free"].get(str(c))
            ]
            if skipped and candidates[0] != chosen_slot:
                prefix_parts.append(
                    tr(
                        f"{slots[candidates[0]]} is already booked for another customer, so for {en_pref} I can offer {slots[chosen_slot]}.",
                        f"{slots[candidates[0]]} पहले से किसी अन्य ग्राहक के लिए बुक है, इसलिए {hi_pref} के लिए {slots[chosen_slot]} उपलब्ध है।",
                    )
                )
            else:
                prefix_parts.append(
                    tr(
                        f"Great, for {en_pref} I can offer {slots[chosen_slot]}.",
                        f"ठीक है, {hi_pref} के लिए {slots[chosen_slot]} उपलब्ध है।",
                    )
                )
        else:
            d["slot"] = None
            d["slot_conflict"] = True
            d["slot_conflicts"] = d.get("slot_conflicts", 0) + 1
            d["ask"] = "slot"
            d["repeat"] = 0
            pref_conflict = (en_pref, hi_pref)
    progress = day_changed or (before_fields != tuple(d.get(k) for k in fields))
    if all(d.get(k) is not None for k in fields) and d.get("intent") is None:
        d["intent"] = "proposal"
    if f.problem and not f.question and not all(d.get(k) is not None for k in fields):
        reaction = f.reaction or react_to_problem(d["problem"], v["appliance"], s["hi"])
        if reaction:
            prefix_parts.append(reaction)
    prefix = (" ".join(prefix_parts) + " ") if prefix_parts else ""

    def ask(k, a, b, why, status="Details"):
        d["repeat"] = (
            d.get("repeat", 0) + 1
            if d.get("ask") == k and not f.question and not progress
            else 0
        )
        d["ask"] = k
        if progress:
            d["stalled"] = 0
        elif not f.question and not agreement and f.intent == "unknown":
            d["stalled"] = d.get("stalled", 0) + 1
        if d["repeat"] >= 2 or d.get("stalled", 0) >= 3:
            return finish(
                "Review",
                tr("I’ll ask a colleague to help.", "टीम आपकी मदद करेगी।"),
                "Unresolved " + k,
                True,
            )
        if (
            k == "problem"
            and (f.slot is not None or f.time_preference is not None)
            and not d["repeat"]
            and not pref_conflict
        ):
            a = (
                ("I have the time. " if f.slot is not None else "")
                + "What’s wrong with your "
                + v["appliance"]
                + "?"
            )
            b = (
                "समय नोट कर लिया। " if f.slot is not None else ""
            ) + "आपकी मशीन में क्या समस्या है?"
        elif k == "landmark" and (f.slot is not None or d["repeat"]):
            a = (
                "I have the time. " if f.slot is not None and not f.problem else ""
            ) + "Which area or nearby place should I tell the technician?"
            b = "कृपया अपने इलाके या पास की किसी जगह का नाम बताइए।"
        elif k == "verify" and d["repeat"]:
            a = "Should I book those details? Say yes, or tell me what needs changing."
            b = "क्या मैं यह समय पक्का कर दूँ, या कुछ बदलना है?"
        return finish(status, prefix + tr(a, b), why, source=s.get("source", ""))

    if day_changed and d.get("ask") == "verify" and not f.ambiguous and not f.time_preference and f.slot is None and not f.question:
        old_slot = v.get("slot")
        if old_slot is not None and s["free"].get(str(old_slot)) and not re.search(r"\b(?:at|around|before|between|after)\s+(?:[0-9]|one|two|three|four|five|six|seven|eight|nine|ten)|\b(?:am|pm)\b|बजे",m):
            d["slot"]=old_slot
            d["repeat"]=0
            return ask("verify",
                f"Yes, {slots[old_slot]} is available {day_text}. Should I move your visit to that time?",
                f"हाँ, {day_text} को {slots[old_slot]} उपलब्ध है। क्या मैं यह समय पक्का कर दूँ?",
                "Same window available on new date; awaiting approval","Verify")
    if pref_conflict is not None:
        en_pref, hi_pref = pref_conflict
        if not labels:
            return finish(
                "Review",
                prefix
                + tr(
                    f"Sorry, all slots {en_pref} are already booked for other customers, and no other slots are available on {day_text}. I haven’t booked anything and will ask our team to help.",
                    f"माफ़ कीजिए, {hi_pref} सभी समय पहले से अन्य ग्राहकों के लिए बुक हैं और {day_text} कोई अन्य समय खाली नहीं है। कोई बुकिंग नहीं की गई है; टीम आपकी मदद करेगी।",
                ),
                "Preferred window full • no compatible slot",
                True,
            )
        return finish(
            "Alternatives",
            prefix
            + tr(
                f"Sorry, all slots {en_pref} are already booked for other customers on {day_text}, so I haven’t booked that. Available time slots are: {labels}. Which one would you like?",
                f"माफ़ कीजिए, {day_text} को {hi_pref} सभी समय पहले से अन्य ग्राहकों के लिए बुक हैं, इसलिए मैंने वह समय बुक नहीं किया है। उपलब्ध समय हैं: {labels}। आप कौन सा समय चुनना चाहेंगे?",
            ),
            "Preferred time window unavailable • booking avoided",
            source=s.get("source", ""),
        )
    if f.ambiguous or d.get("pending_time"):
        return ask(
            "slot",
            "Which window works? " + labels,
            "कौन सा समय ठीक है? " + labels,
            "Ambiguous time",
            "Clarify",
        )
    if not labels and d.get("intent") == "reschedule":
        return finish(
            "Review",
            tr(
                f"I don’t see another opening on {day_text}. I’ll ask the team to find one.",
                f"{day_text} दूसरा समय खाली नहीं है। टीम आपकी मदद करेगी।",
            ),
            "No other available slot",
            True,
        )
    slot = d.get("slot")
    if (
        slot is not None
        and s["free"].get(str(slot))
        and not (slot == v["slot"] and same_day_reschedule)
    ):
        d.pop("slot_conflicts", None)
    if slot is not None and (
        not s["free"].get(str(slot)) or (slot == v["slot"] and same_day_reschedule)
    ):
        occupied = not s["free"].get(str(slot))
        chosen = slots[slot]
        d["slot"] = None
        d["slot_conflict"] = True
        d["slot_conflicts"] = d.get("slot_conflicts", 0) + 1
        d["ask"] = "slot"
        d["repeat"] = 0
        if not labels:
            return finish(
                "Review",
                tr(
                    f"Sorry, {chosen} is already booked for another customer, and no other time slots are available tomorrow. I haven’t booked it and will ask our team to help.",
                    f"माफ़ कीजिए, {chosen} का समय पहले से किसी अन्य ग्राहक के लिए बुक है और कल कोई अन्य समय खाली नहीं है। कोई बुकिंग नहीं की गई है; टीम आपकी मदद करेगी।",
                )
                if occupied
                else tr(
                    "No other windows are free. I’ll ask our team.",
                    "कोई समय खाली नहीं है। टीम मदद करेगी।",
                ),
                "Requested slot already allotted • no compatible slot"
                if occupied
                else "No compatible slot",
                True,
            )
        if d["slot_conflicts"] >= 4:
            return finish(
                "Review",
                tr(
                    f"Sorry, {chosen} is also unavailable. I’ll ask a colleague to help find a time for you.",
                    f"माफ़ कीजिए, {chosen} का समय भी उपलब्ध नहीं है। टीम आपकी मदद करेगी।",
                ),
                "Repeated slot conflicts",
                True,
            )
        if occupied:
            return finish(
                "Alternatives",
                prefix
                + tr(
                    f"Sorry, {chosen} is already booked for another customer, so I haven’t booked that slot. Available time slots are: {labels}. Which one would you like?",
                    f"माफ़ कीजिए, {chosen} का समय पहले से किसी अन्य ग्राहक के लिए बुक है, इसलिए मैंने वह समय बुक नहीं किया है। उपलब्ध समय हैं: {labels}। आप कौन सा समय चुनना चाहेंगे?",
                ),
                "Requested slot already allotted to another customer • booking avoided",
                source=s.get("source", ""),
            )
        return finish(
            "Alternatives",
            prefix
            + tr(
                f"{chosen} is already your current slot. Available new time slots are: {labels}. Which one would you like?",
                f"{chosen} आपका वर्तमान समय ही है। नए उपलब्ध समय हैं: {labels}। आप कौन सा समय चुनना चाहेंगे?",
            ),
            "Requested slot unchanged during reschedule",
            source=s.get("source", ""),
        )
    if d.get("intent") not in ["confirm", "reschedule", "proposal"]:
        return ask("intent", MENU, HINDI, "Need visit choice", "Clarify")
    can_keep = (
        d.get("intent") == "confirm"
        and not d.get("slot_conflict")
        and target_day == v.get("day")
        and v["slot"] is not None
        and bool(s["free"].get(str(v["slot"])))
    )
    # Follow the customer's order. Avoid asking the time on three consecutive turns.
    if can_keep and d.get("slot") is None and progress and not f.question:
        if not d.get("problem"):
            return ask(
                "problem",
                f"What’s wrong with your {v['appliance']}?",
                "मशीन में क्या समस्या है?",
                "Need problem",
            )
        if not d.get("landmark"):
            return ask(
                "landmark",
                "Which area or landmark is nearby?",
                "आपका इलाका या पास की जगह कौन सी है?",
                "Need landmark",
            )
        return ask(
            "slot",
            f"Can we keep {slots[v['slot']]} or would you prefer another time?",
            f"क्या {slots[v['slot']]} का समय रखूँ या बदलूँ?",
            "Need slot",
        )
    for k, a, b in [
        (
            "slot",
            (
                f"Does the {slots[v['slot']]} time slot still work for {day_text}?"
                if can_keep
                else f"What time works for you {day_text}? Available time slots: "
                + labels
            ),
            (
                f"{day_text} आपके लिए कौन सा समय ठीक रहेगा? क्या "
                + slots[v["slot"]]
                + " का समय ठीक है?"
                if can_keep
                else f"{day_text} आपके लिए कौन सा समय ठीक रहेगा? उपलब्ध समय: " + labels
            ),
        ),
        (
            "problem",
            "What’s wrong with your " + v["appliance"] + "?",
            "आपकी मशीन में क्या समस्या है?",
        ),
        (
            "landmark",
            "Which area or landmark is nearby?",
            "आपका इलाका या पास की जगह कौन सी है?",
        ),
    ]:
        if d.get(k) is None:
            return ask(k, a, b, "Need " + k)
    summary = f"{d['problem']} · {d['landmark']} · {day_text} · {slots[slot]}"
    if (
        accepting
        and not f.question
        and not any(
            [
                f.problem,
                f.landmark,
                f.slot is not None,
                f.time_preference is not None,
                day_changed,
            ]
        )
    ):
        d["ask"] = "done"
        changed = slot != v["slot"] or target_day != v.get("day")
        return finish(
            "Rescheduled" if changed else "Confirmed",
            tr(f"All set for {day_text}, ", f"{day_text} का समय पक्का है, ")
            + slots[slot],
            ("Waitlist accepted" if v["position"] else "Customer approved")
            + " • qualified technician available",
            target=slot,
            target_day=target_day,
        )
    return ask(
        "verify",
        "I’ve noted “"
        + d["problem"].rstrip(".!।")
        + f"”. Shall I confirm the visit for {day_text} in "
        + d["landmark"].title()
        + " from "
        + slots[slot]
        + "?",
        summary + "। क्या यह सही है?",
        "Awaiting explicit read-back approval",
        "Verify",
    )


def human(s):
    a = interrupt({"reason": s["reason"], "id": s["v"]["id"]})
    if a == "cancel":
        return out(
            "Cancelled",
            "Visit cancelled by operator.",
            "Operator verified cancellation",
        )
    if a == "hold":
        return out("Held", "Dispatch withheld.", "Operator took ownership")
    v = s["v"]
    v["details"]["repeat"] = 0
    v["details"]["stalled"] = 0
    for key in ("failed_windows","slot_conflicts","invalid","retries","redirects","unclear_turns"):
        v["details"].pop(key,None)
    return dict(
        v=v,
        **out(
            "Clarify",
            "Please continue with the customer.",
            "Operator reopened conversation",
        ),
    )


def route(s):
    if s.get("review"):
        return "human"
    if s.get("status"):
        return END
    return "decision" if s.get("facts") else "detail"


from contextvars import ContextVar
from functools import wraps
from time import perf_counter

node_log = ContextVar("node_log", default=None)

def measured(node):
    @wraps(node)
    def invoke(state):
        start=perf_counter()
        try:
            return node(state)
        finally:
            records=node_log.get()
            if records is not None:
                records.append(dict(node=node.__name__,ms=round((perf_counter()-start)*1000,2)))
    return invoke

builder = StateGraph(Turn)
for node in [calling, detail, decision, human]:
    builder.add_node(node.__name__, measured(node))
builder.add_edge(START, "calling")
for name in ["calling", "detail", "decision"]:
    builder.add_conditional_edges(name, route)
builder.add_edge("human", END)
checkpoint_db = sqlite3.connect("data/checkpoints.db", check_same_thread=False)
checkpoint_db.execute("PRAGMA journal_mode=WAL")
checkpoint_db.execute("PRAGMA synchronous=NORMAL")
graph = builder.compile(checkpointer=SqliteSaver(checkpoint_db))

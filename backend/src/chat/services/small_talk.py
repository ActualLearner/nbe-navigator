"""Greetings and thanks. Searching for "hi" finds documents, but none that matter."""

from __future__ import annotations

import re

_HELLO = re.compile(
    r"(hi+|hello|hey|hiya|greetings|selam|good (morning|afternoon|evening|day)|"
    r"who are you|what are you|what can you do|what do you do|how can you help( me)?|"
    r"help|how are you( doing)?|test)( there| birr ai| again| everyone)?",
    re.I,
)
_THANKS = re.compile(
    r"(ok(ay)?|great|perfect|nice|cool)|"
    r"((ok(ay)?|great|perfect) )?(thanks?( you)?|thx|cheers)"
    r"( so much| very much| a lot| birr ai)?",
    re.I,
)
_HELLO_AMHARIC = re.compile(r"(ሰላም|ጤና ይስጥልኝ|እንደምን (ነህ|ነሽ|ናችሁ|አለህ|አለሽ|አደርክ|አደርሽ))")

_HELLO_REPLY = (
    "Hello! Ask me about Ethiopia's financial and tax rules: directives, "
    "proclamations, reports and notices from the National Bank, the Ministry of "
    "Revenue, the Capital Market Authority and the Securities Exchange. Answers link "
    "to the page they come from.\n\n"
    "For example: *How much cash can a company withdraw in a day?*"
)
_HELLO_REPLY_AMHARIC = (
    "ሰላም! ስለ ኢትዮጵያ የፋይናንስ እና የታክስ መመሪያዎች፣ አዋጆች እና ሪፖርቶች ይጠይቁኝ። "
    "መልሶቹ የተወሰዱበትን ሰነድ እና ገጽ ያሳያሉ።"
)
_THANKS_REPLY = "Glad to help. Ask me anything else about the documents."


def small_talk_reply(text: str) -> str | None:
    """The reply to a message that is only a greeting or thanks, else None."""
    words = " ".join(re.sub(r"[^\w\s]", " ", text or "").split())
    if _HELLO.fullmatch(words):
        return _HELLO_REPLY
    if _HELLO_AMHARIC.fullmatch(words):
        return _HELLO_REPLY_AMHARIC
    if _THANKS.fullmatch(words):
        return _THANKS_REPLY
    return None

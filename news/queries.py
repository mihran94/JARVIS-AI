"""Extract an explicit public-news query without sending conversation history."""
import re
from core.conversation import self_update_argument


def news_query_argument(text):
    if self_update_argument(text) is not None:
        return None
    text = ' '.join(text.split())[:300]
    if (text.startswith(('"', '“', '‘')) or re.search(
            r"(?i)^(?:don't|do not|no|stop|disable|pause)\s+(?:(?:give|show|tell|search)\s+)?news\b|"
            r'\bnews\s+(?:off|stop|disable|pause)\b|வேண்டாம்|நிறுத்து', text)):
        return None
    if not re.search(r'\bnews\b|நியூஸ்|செய்தி', text, re.I):
        return None
    if re.search(r'\b(panel|settings|button|menu|open|close)\b|திற|மூடு', text, re.I):
        return None
    text = re.sub(r'(?i)\bin detail\b', ' ', text)
    query = re.sub(r'(?i)\b(news|update|updates|today|latest|current|headlines|tell|show|search|me|please|web|for|about|the|'
                   r'all|ellam|sollu|pannu|paaru|paru|explain|detail|details|detailed|viriva)\b|'
                   r'நியூஸ்|செய்திகளை|செய்திகள்|செய்தி|சொல்லுங்கள்|சொல்லுங்க|சொல்லு|'
                   r'இன்றைய|இன்னைக்கு|இன்று|இப்போதைய|விரிவாக|விரிவா|எல்லாம்|முழுவதும்|அப்டேட்|தேடு|பாரு|விளக்கு', ' ', text)
    # Python's \w omits Tamil combining vowel signs; retain the whole block.
    query = re.sub(r'[^\w\s\u0b80-\u0bff-]', ' ', query, flags=re.UNICODE)
    return ' '.join(query.split())[:160]

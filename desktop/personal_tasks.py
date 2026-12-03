"""Bounded human-utterance routing for reminders and reviewed Google work."""
from datetime import datetime, timedelta
import json
import re
from core.conversation import addressed_request
from core.personal_runtime import in_zone, wall
from core import natural_commands, personal_language, time_words

DAYS={'monday':0,'tuesday':1,'wednesday':2,'thursday':3,'friday':4,'saturday':5,'sunday':6,
      'திங்கள்':0,'செவ்வாய்':1,'புதன்':2,'வியாழன்':3,'வெள்ளி':4,'சனி':5,'ஞாயிறு':6}


#: The clock a part of the day names when no hour was given.
PART_CLOCK={'morning':'09:00','noon':'12:00','afternoon':'14:00','evening':'18:00','night':'21:00'}

#: The words that say the owner means today, so the time is not moved.
_TODAY_WORDS=('today','இன்று','இன்றை','innikku','indikku')


def when(text,now,zone,default_time=None):
    """The moment a phrase names, in the owner's own time zone.

    The phrase may be English, Tamil or Tanglish, and it may name the day
    and the hour in any order.
    """
    text=text.strip().casefold();now=in_zone(now,zone);day=now.date()
    numbers={'one':'1','two':'2','three':'3','four':'4','five':'5','six':'6','seven':'7',
             'eight':'8','nine':'9','ten':'10','eleven':'11','twelve':'12','ஒன்பது':'9','ஏழு':'7','எட்டு':'8'}
    for word,digit in numbers.items():text=re.sub(r'(?<!\w)'+word+r'(?!\w)',digit,text)
    found=time_words.find_when(text) or {}
    date=found.get('date')
    if date:day=datetime.fromisoformat(date).date()
    elif found.get('day_offset') is not None:day+=timedelta(days=found['day_offset'])
    elif found.get('weekday') is not None:day+=timedelta(days=(found['weekday']-now.weekday())%7 or 7)
    clock=found.get('clock')
    if not clock and found.get('part'):clock=PART_CLOCK[found['part']]
    if not clock:
        if default_time:clock=default_time
        else:raise ValueError('Include a time, for example tomorrow at 9 AM.')
    result=wall(day,clock,zone)
    if result.timestamp()<=now.timestamp():
        if day==now.date() and not date and not any(x in text for x in _TODAY_WORDS):
            result=wall(day+timedelta(days=1),clock,zone)
        else:raise ValueError('Choose a future time.')
    return result


def parse_management(text,now=None,zone='system'):
    raw=addressed_request(text).strip().strip(' .!?');now=now or datetime.now().astimezone()
    low=raw.casefold()
    if low in ('show what you completed today','what did you complete today','இன்று முடித்த வேலைகளைக் காட்டு','innikku mudicha velai kaattu'):
        return {'mode':'read','kind':'history'}
    if low in ('read my important emails','என் முக்கிய மின்னஞ்சல்களை படி','mukkiyamaana email padi'):
        return {'mode':'read','kind':'emails'}
    if low in ('show my pending tasks','pending tasks kaattu','நிலுவை பணிகளை காட்டு'):
        return {'mode':'read','kind':'pending'}
    if low in ('show reminders','list reminders','நினைவூட்டல்களை காட்டு','reminders kaattu'):
        return {'mode':'read','kind':'reminders'}
    if low in ('traffic to my next appointment','next appointment traffic', 'அடுத்த சந்திப்புக்கு போக்குவரத்து'):
        return {'mode':'route','kind':'route','traffic':True}
    if low in ('what time should i leave','eppo kilambanum','நான் எப்போது கிளம்ப வேண்டும்'):
        return {'mode':'route','kind':'route'}
    if low in ('prepare an email reply','மின்னஞ்சல் பதில் தயார் செய்','email reply ready pannu'):
        return {'mode':'clarify','message':'Say: prepare email to ADDRESS subject SUBJECT body MESSAGE. Nothing will be sent.'}
    match=re.fullmatch(r'(?:remind me|நினைவூட்டு|nyabagam pannu)\s+(.+?)\s+(?:to|பற்றி)\s+(.+)',raw,re.I)
    if match:
        return {'mode':'local','kind':'reminder','text':match[2],'due':when(match[1],now,zone)}
    # Keep the existing 24-hour reminder/alarm syntax and its custom label.
    # Modern "... to SUBJECT" above takes precedence over this older form.
    from core.reminders import COMMAND
    legacy=COMMAND.fullmatch(raw)
    if legacy and (legacy['reminder'] or legacy['alarm']) and (legacy['text'] or legacy['alarm']):
        moment=' '.join(x for x in (legacy['day'],legacy['time']) if x)
        return {'mode':'local','kind':'alarm' if legacy['alarm'] else 'reminder',
                'text':legacy['text'] or 'Wake up','due':when(moment,now,zone)}
    # The owner's own words, in the three languages.
    natural=_natural(raw,now,zone)
    if natural is not None:return natural
    match=re.fullmatch(r'(?:remind me|நினைவூட்டு|nyabagam pannu)\s+(.+)',raw,re.I)
    if match:return {'mode':'clarify','message':'What should I remind you about? Say: remind me tomorrow at 9 AM to call the clinic.'}
    match=re.fullmatch(r'(?:wake me|wake me up|alarm|அலாரம்|என்னை எழுப்பு)\s+(?:at\s+)?(.+)',raw,re.I)
    if match:return {'mode':'local','kind':'alarm','text':'Wake up','due':when(match[1],now,zone)}
    match=re.fullmatch(r'(?:snooze|தள்ளிவை)\s+(?:for\s+)?(\d+)\s*(?:minutes?|நிமிடம்)',raw,re.I)
    if match:return {'mode':'control','kind':'snooze','id':'last','minutes':int(match[1])}
    if low in ('mark this task complete','இந்த பணியை முடி','intha task mudichidu'):
        return {'mode':'clarify','message':'Which task ID should I complete? Say: mark task ID complete.'}
    match=re.fullmatch(r'(snooze|dismiss|cancel reminder|reminder cancel|நினைவூட்டல் ரத்து|தள்ளிவை)\s*(\w+)?(?:\s+(?:for\s+)?(\d+)\s*(?:minutes?|நிமிடம்))?',raw,re.I)
    if match:
        verb=match[1].casefold();action='snooze' if verb in ('snooze','தள்ளிவை') else 'dismiss' if verb=='dismiss' else 'cancel'
        return {'mode':'control','kind':action,'id':match[2] or 'last','minutes':int(match[3] or 10)}
    match=re.fullmatch(r'(?:reschedule reminder|move reminder|நேரம் மாற்று)\s+(\w+)\s+(?:to\s+)?(.+)',raw,re.I)
    if match:return {'mode':'control','kind':'reschedule','id':match[1],'due':when(match[2],now,zone)}
    match=re.fullmatch(r'(?:add (?:a )?(?:new )?task|task add pannu|புதிய பணி சேர்)\s+(.+?)(?:\s+(?:for|due|நாளுக்காக)\s+(.+))?',raw,re.I)
    if match:
        if match[1].casefold() in ('for tomorrow','tomorrow','நாளை'):
            return {'mode':'clarify','message':'What is the task title? Say: add task call the clinic for tomorrow.'}
        values={'title':match[1]}
        if match[2]:values['due']=when(match[2],now,zone,default_time='23:59').date().isoformat()+'T00:00:00Z'
        return {'mode':'write','kind':'create_task','arguments':{'values':values}}
    match=re.fullmatch(r'(?:mark (?:this )?task|task|பணியை)\s+(\S+)\s+(?:complete|completed|முடி|mudichidu)',raw,re.I)
    if match:return {'mode':'write','kind':'complete_task','arguments':{'id':match[1]}}
    match=re.fullmatch(r'(?:rename task|task பெயர் மாற்று)\s+(\S+)\s+(?:to\s+)?(.+)',raw,re.I)
    if match:return {'mode':'write','kind':'update_task','arguments':{'id':match[1],'values':{'title':match[2]}}}
    match=re.fullmatch(r'(?:prioritize task|task priority)\s+(\S+)\s+(\d)',raw,re.I)
    if match:return {'mode':'write','kind':'prioritize_task','arguments':{'id':match[1],'priority':int(match[2])}}
    match=re.fullmatch(r'(?:prepare reply to email|மின்னஞ்சலுக்கு பதில் தயார்)\s+(\S+)\s+with\s+(.+)',raw,re.I)
    if match:return {'mode':'reply','kind':'draft_reply','id':match[1],'body':match[2]}
    match=re.fullmatch(r'(?:prepare email to|email draft to|மின்னஞ்சல் தயார்)\s+(\S+)\s+subject\s+(.+?)\s+body\s+(.+)',raw,re.I)
    if match:return {'mode':'write','kind':'create_draft','arguments':dict(to=match[1],subject=match[2],body=match[3])}
    match=re.fullmatch(r'(?:move|reschedule|மாற்று)\s+(?:my\s+)?appointment(?:\s+(\S+))?\s+to\s+(.+)',raw,re.I)
    if match:return {'mode':'move_event','kind':'update_event','id':match[1] or 'next','when':match[2]}
    match=re.fullmatch(r'(?:cancel appointment|appointment cancel pannu|சந்திப்பை ரத்து செய்)\s+(\S+)',raw,re.I)
    if match:return {'mode':'write','kind':'delete_event','arguments':{'id':match[1]}}
    match=re.fullmatch(r'(?:create appointment|appointment create pannu|சந்திப்பு உருவாக்கு)\s+(.+?)\s+on\s+(.+?)\s+for\s+(\d+)\s+minutes(?:\s+at\s+(.+))?',raw,re.I)
    if match:
        start=when(match[2],now,zone);end=start+timedelta(minutes=int(match[3]))
        return {'mode':'write','kind':'create_event','arguments':{'values':{
            'summary':match[1],'start':{'dateTime':start.isoformat()},'end':{'dateTime':end.isoformat()},'location':match[4] or ''}}}
    match=re.fullmatch(r'(?:move task|task due date|பணி தேதி மாற்று)\s+(\S+)\s+(?:to\s+)?(.+)',raw,re.I)
    if match:return {'mode':'write','kind':'update_task','arguments':{'id':match[1],'values':{
        'due':when(match[2],now,zone,default_time='23:59').date().isoformat()+'T00:00:00Z'}}}
    match=re.fullmatch(r'(?:format document|document format pannu|ஆவண வடிவம்)\s+(\S+)\s+tab\s+(\S+)\s+text\s+"(.+?)"\s+(bold|italic|underline|strikethrough)\s+(on|off)',raw,re.I)
    if match:return {'mode':'write','kind':'format_document','arguments':{
        'id':match[1],'tab_id':match[2],'text':match[3],'style':{match[4].lower():match[5].lower()=='on'}}}
    match=re.fullmatch(r'(?:read document|ஆவணத்தை படி)\s+(\S+)',raw,re.I)
    if match:return {'mode':'read','kind':'document','id':match[1]}
    match=re.fullmatch(r'(?:read sheet|ஷீட்டை படி)\s+(\S+)(?:\s+range\s+(\S+))?',raw,re.I)
    if match:return {'mode':'read','kind':'sheet','id':match[1],'range':match[2] or 'A1:B2'}
    match=re.fullmatch(r'(?:create document|ஆவணம் உருவாக்கு)\s+(.+?)\s+with\s+(.+)',raw,re.I)
    if match:return {'mode':'write','kind':'create_document','arguments':{'title':match[1],'body':match[2]}}
    match=re.fullmatch(r'(?:create spreadsheet|ஷீட் உருவாக்கு)\s+(.+)',raw,re.I)
    if match:return {'mode':'write','kind':'create_sheet','arguments':{'title':match[1]}}
    match=re.fullmatch(r'(?:find contact|contact thedu|தொடர்பை தேடு)\s+(.+)',raw,re.I)
    if match:return {'mode':'read','kind':'contacts','query':match[1]}
    match=re.fullmatch(r'(?:find file|file thedu|கோப்பை தேடு)\s+(.+)',raw,re.I)
    if match:return {'mode':'read','kind':'files','query':match[1]}
    match=re.fullmatch(r'(?:open meet|meet திற)\s+(\S+)',raw,re.I)
    if match:return {'mode':'meet','kind':'meet','id':match[1]}
    # Complex edits can be reviewed using structured arguments in the existing
    # panel. It is still an inert proposal, never a shell or model action.
    match=re.fullmatch(r'review google\s+(\w+)\s+(\{.+\})',raw,re.I)
    if match:return {'mode':'write','kind':match[1].lower(),'arguments':json.loads(match[2])}
    # An email draft, with the subject and body marked the natural way.
    match=re.fullmatch(r'(?:prepare email to|email draft to|மின்னஞ்சல் தயார்|email ready)\s+(.+)',raw,re.I)
    if match:
        parts=natural_commands.split_email(match[1])
        if parts:return {'mode':'write','kind':'create_draft','arguments':parts}
    return None


def _natural(raw,now,zone):
    """The request in the owner's own words, when it is not a fixed form.

    Only the commands the owner already has are read here. Nothing is
    carried out, and a request without a subject is a question, not a
    guess.
    """
    cleaned=natural_commands.strip_politeness(raw)
    if not cleaned:return None
    lowered=cleaned.casefold()
    # Which family of command is this? The verb decides, so an English
    # sentence without one is never read as a reminder.
    if _names(lowered,natural_commands.WAKE_VERBS):
        spoken=natural_commands.slots(cleaned,natural_commands.WAKE_VERBS)
        if spoken and spoken['when'] and spoken['when'].get('clock'):
            return {'mode':'local','kind':'alarm','text':'Wake up',
                    'due':_due_from(spoken['when'],now,zone)}
    if _names(lowered,natural_commands.TASK_VERBS):
        spoken=natural_commands.slots(cleaned,natural_commands.TASK_VERBS)
        if spoken and spoken['subject']:
            values={'title':spoken['subject']}
            if spoken['when']:
                values['due']=_due_from(spoken['when'],now,zone,default_time='23:59').date().isoformat()+'T00:00:00Z'
            return {'mode':'write','kind':'create_task','arguments':{'values':values}}
    if _names(lowered,natural_commands.REMINDER_VERBS) or _names_tamil_day(cleaned):
        spoken=natural_commands.slots(cleaned,natural_commands.REMINDER_VERBS)
        if spoken and spoken['subject'] and spoken['when']:
            try:due=_due_from(spoken['when'],now,zone)
            except ValueError:due=None
            if due is not None:
                return {'mode':'local','kind':'reminder','text':spoken['subject'],'due':due}
            return {'mode':'clarify','message':personal_language.reply('clarify_time',
                personal_language.detect(raw),text=spoken['subject'])}
    return None


def _names(lowered,words):
    """True when the utterance starts with one of the words."""
    for word in sorted(words,key=len,reverse=True):
        if lowered.startswith(word+' ') or lowered==word:
            return True
    return False


def _names_tamil_day(text):
    """True when the utterance names a day in Tamil or Tanglish.

    That is how a Tamil reminder is spoken without the word "remind".
    An English sentence without a verb is never read as a reminder.
    """
    for word in time_words.DAY_WORDS:
        if word.isascii() and word.casefold() in ('today','todays','tomorrow','tomorrows','tonight','yesterday'):
            continue
        if word in text or word.casefold() in text.casefold():
            return True
    return False


def _due_from(found,now,zone,default_time=None):
    """The moment a found time names, in the owner's own time zone."""
    text=[]
    if found.get('date'):text.append(found['date'])
    if found.get('day_offset') is not None:
        text.append({0:'today',1:'tomorrow'}.get(found['day_offset'],'tomorrow'))
    if found.get('weekday') is not None:
        text.append(time_words.WEEKDAY_NAMES.get(found['weekday'],''))
    if found.get('part'):text.append(found['part'])
    if found.get('clock'):text.append(found['clock'])
    phrase=' '.join(text)
    if not phrase:raise ValueError('Include a time, for example tomorrow at 9 AM.')
    return when(phrase,now,zone,default_time=default_time)

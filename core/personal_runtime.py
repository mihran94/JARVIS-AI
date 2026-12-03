"""Durable local notification delivery, using Reminders storage and TaskQueue jobs.

Only read-only sync is automatic. This module never calls Maps or writes to
Google. A notification receipt proves presentation requested/rendered, not
that a person heard it. Interrupted presentations require explicit retry.
"""
from core.task_priority import label as task_label
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

from core.reminders import Reminders
from core.google.accounts import GoogleService
from core.google.services import redact
from core import personal_language, timezones

SETTINGS = 'personal:scheduling'
CATEGORY_FLAGS = {'alarm':'wake_enabled','briefing':'briefing_enabled','evening':'evening_enabled',
                  'appointment':'appointments_enabled','deadline':'tasks_enabled','departure':'departure_enabled','email':'email_enabled'}
DEFAULTS = dict(enabled=False, wake_enabled=True, briefing_enabled=True, evening_enabled=True,
                appointments_enabled=True, tasks_enabled=True, departure_enabled=True, timezone='system', wake_time='07:00',
                morning_time='08:00', evening_time='20:00', deadline_time='09:00',
                appointment_minutes=15, sync_seconds=300, late_minutes=30,
                email_enabled=False, email_query='is:important is:unread', speak=True,
                language='en', calendar_id='primary', task_list='@default')


def in_zone(moment, zone):
    """The same instant, expressed in the owner's time zone."""
    if moment.tzinfo is None:
        moment = moment.astimezone()
    if zone == 'system':
        return moment.astimezone()
    if zone == 'UTC':
        return moment.astimezone(timezone.utc)
    return moment.astimezone(timezones.resolve(zone))


def wall(day, clock, zone):
    """The instant a wall-clock time names, with the DST gap handled.

    A time inside a spring-forward gap rolls forward past the transition,
    so it fires once and never twice. An ambiguous autumn time takes the
    first of its two instants.
    """
    return in_zone(timezones.wall_moment(day, clock, zone), zone)


def epoch(value, zone='system'):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return in_zone(value, zone).timestamp()


class PersonalRuntime:
    def __init__(self, store, reminders=None, queue=None, now=None):
        self.store = store
        self.reminders = reminders or Reminders(store)
        self.queue = queue
        self.now = now or (lambda: datetime.now(timezone.utc))

    def settings(self):
        values = {**DEFAULTS, **(self.store.get(SETTINGS, {}) or {})}
        values['language'] = personal_language.normalize(values.get('language'))
        return values

    def timezone_status(self):
        """What this machine can do with time zones, in plain facts."""
        return timezones.status()

    def zone_error(self):
        """Why the configured time zone cannot be used, or an empty string.

        On Windows a named zone needs the tzdata package. When it is not
        there the runtime says so and does nothing, instead of quietly
        using a different clock.
        """
        try:
            timezones.resolve(self.settings()['timezone'])
        except timezones.TimezoneUnavailable as error:
            return str(error)
        return ''

    def configure(self, changes):
        values = {**self.settings(), **changes}
        values['language'] = personal_language.normalize(values.get('language'))
        # No guessed offset if the zone database is missing. The refusal
        # names the exact command the owner may approve.
        timezones.resolve(values['timezone'])
        for key in ('wake_time', 'morning_time', 'evening_time', 'deadline_time'):
            datetime.strptime(values[key], '%H:%M')
        for key, low, high in [('sync_seconds',60,3600), ('late_minutes',1,1440),
                               ('appointment_minutes',0,1440)]:
            values[key] = max(low, min(high, int(values[key])))
        if len(values['email_query']) > 500:
            raise ValueError('Keep the email filter under 500 characters.')
        self.store.set(SETTINGS, values)
        return values

    def schedule(self, text, due, *, key=None, kind='reminder', source='Local reminder',
                 source_link='', repeat='', cloud=False, expires=None):
        settings = self.settings()
        due = in_zone(due, settings['timezone'])
        key = key or sha256((text + due.isoformat()).encode()).hexdigest()
        ident = sha256(('personal:' + key).encode()).hexdigest()[:16]
        item = dict(id=ident, due=due.isoformat(), due_epoch=due.timestamp(),
                    text=redact(text), kind=kind, source=source, source_link=source_link,
                    state='scheduled', repeat=repeat, cloud=cloud, key=key,
                    expires=expires, timezone=settings['timezone'])
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM config WHERE key=?', (Reminders.KEY,)).fetchone()
            items = json.loads(row[0]) if row else []
            existing = next((x for x in items if x['id'] == ident), None)
            ledger = db.execute('SELECT status FROM jobs WHERE id=?', (ident,)).fetchone()
            # Terminal outcomes and owner snoozes/dismissals survive sync.
            if ledger and ledger['status'] not in ('scheduled',):
                return existing or item
            if existing and existing.get('state') != 'scheduled':
                return existing
            if existing and existing.get('owner_override'):
                if cloud:
                    existing.update(expires=expires,text=redact(text),source_link=source_link)
                    detail=json.dumps(existing,ensure_ascii=False)
                    db.execute('INSERT OR REPLACE INTO config VALUES (?,?)',(Reminders.KEY,json.dumps(items)))
                    for table in ('jobs','tasks'):
                        db.execute(f'UPDATE {table} SET detail=? WHERE id=?',(detail,ident))
                return existing
            items = [x for x in items if x['id'] != ident] + [item]
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)', (Reminders.KEY,json.dumps(items)))
            detail = json.dumps(item, ensure_ascii=False)
            db.execute("INSERT INTO jobs(id,app,status,detail) VALUES (?,'Personal reminder','scheduled',?) "
                       "ON CONFLICT(id) DO UPDATE SET detail=excluded.detail WHERE jobs.status='scheduled'", (ident,detail))
            db.execute("INSERT INTO tasks(id,kind,status,detail) VALUES (?,'personal_reminder','scheduled',?) "
                       "ON CONFLICT(id) DO UPDATE SET detail=excluded.detail WHERE tasks.status='scheduled'", (ident,detail))
        return item

    def reconcile(self, source, live_keys):
        """Cancel removed/rescheduled cloud items only after a successful snapshot."""
        for item in self.reminders.items():
            if (item.get('source') == source and item.get('cloud')
                    and item.get('key') not in live_keys and item.get('state') == 'scheduled'):
                self.control(item['id'], 'cancel')

    def controls(self):
        return self.reminders.items()

    def control(self, ident, action, *, minutes=10, due=None):
        now = self.now()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT value FROM config WHERE key=?', (Reminders.KEY,)).fetchone()
            items = json.loads(row[0]) if row else []
            item = next((x for x in items if x['id'] == ident), None)
            if item is None:
                raise ValueError('Choose an existing reminder ID.')
            if item.get('state')=='dispatching':
                raise ValueError('Wait for the current presentation to finish.')
            if action=='cancel' and item.get('state')=='completed':
                raise ValueError('This reminder was already presented. Use dismiss; presentation cannot be undone.')
            item.setdefault('attempts',[]).append({k:item.get(k) for k in ('state','due','presented_at','outcome')})
            if action in ('cancel','dismiss'):
                item['state'] = 'cancelled' if action == 'cancel' else 'dismissed'
            elif action in ('snooze','reschedule','retry'):
                if item.get('state') == 'dispatching':
                    raise ValueError('Wait for the current presentation to finish.')
                target = due or now + timedelta(minutes=max(1,int(minutes)))
                item.update(state='scheduled', due=in_zone(target,self.settings()['timezone']).isoformat(),
                            due_epoch=target.timestamp(), owner_override=True)
            else:
                raise ValueError('Unknown reminder control.')
            detail=json.dumps(item,ensure_ascii=False)
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)',(Reminders.KEY,json.dumps(items)))
            for table in ('jobs','tasks'):
                db.execute(f'UPDATE {table} SET status=?,detail=? WHERE id=?',(item['state'],detail,ident))
        return item

    def claim_due(self, *, available=True):
        if not available:
            return []
        if self.zone_error():
            # The configured zone cannot be resolved here, so nothing is
            # claimed and nothing is fired at the wrong time.
            self.store.set('personal:last_sync_error', self.zone_error())
            return []
        now=self.now().timestamp();settings=self.settings();ready=[]
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT value FROM config WHERE key=?',(Reminders.KEY,)).fetchone()
            items=json.loads(row[0]) if row else []
            for item in items:
                state=item.get('state','scheduled')
                ledger=db.execute('SELECT status FROM jobs WHERE id=?',(item['id'],)).fetchone()
                if state=='dispatching':
                    # No duplicate replay after a crash between UI presentation and ack.
                    if ledger and ledger['status']=='interrupted':
                        item['state']='uncertain'
                    continue
                if state!='scheduled': continue
                if item.get('source') == 'Wake alarm' and (not settings['enabled'] or not settings['wake_enabled']): continue
                if item.get('cloud') and not settings.get(CATEGORY_FLAGS.get(item.get('kind'),''),True): continue
                due=item.get('due_epoch',epoch(item['due'],settings['timezone']))
                if due>now: continue
                if item.get('cloud') and not settings['enabled']:
                    continue
                stale = item.get('cloud') and (item.get('expires') or 0)<now
                if stale and now-due <= settings['late_minutes']*60:
                    continue
                if ledger and ledger['status'] not in ('scheduled',): continue
                late=now-due
                state='missed' if late>settings['late_minutes']*60 else 'dispatching'
                item.update(state=state, late_seconds=max(0,late))
                detail=json.dumps(item,ensure_ascii=False)
                for table in ('jobs','tasks'):
                    if table=='jobs':
                        db.execute("INSERT OR IGNORE INTO jobs(id,app,status,detail) VALUES (?,'Personal reminder','scheduled',?)",(item['id'],detail))
                    else:
                        db.execute("INSERT OR IGNORE INTO tasks(id,kind,status,detail) VALUES (?,'personal_reminder','scheduled',?)",(item['id'],detail))
                    db.execute(f'UPDATE {table} SET status=?,detail=? WHERE id=?',('running' if state=='dispatching' else state,detail,item['id']))
                if state=='dispatching': ready.append(dict(item))
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)',(Reminders.KEY,json.dumps(items)))
        for item in items:
            if item.get('state') == 'missed' and item.get('kind') == 'briefing' and not item.get('cloud'):
                zone=settings['timezone'];tomorrow=in_zone(self.now(),zone).date()+timedelta(days=1)
                self.schedule(item['text'],wall(tomorrow,item['due'][11:16],zone),
                              kind='briefing',key=f'daily-local:{tomorrow}')
        return ready

    def acknowledge(self, ident, *, outcome, speech_requested=False):
        if outcome not in ('ui_rendered','desktop_requested','failed'):
            raise ValueError('Record only an observed presentation outcome.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT value FROM config WHERE key=?',(Reminders.KEY,)).fetchone()
            items=json.loads(row[0]) if row else []
            item=next((x for x in items if x['id']==ident),None)
            if item is None or item.get('state')!='dispatching': return
            item.update(state='failed' if outcome=='failed' else 'completed',
                        outcome=outcome, presented_at=self.now().isoformat(),
                        speech_requested=bool(speech_requested))
            detail=json.dumps(item,ensure_ascii=False)
            for table in ('jobs','tasks'):
                db.execute(f'UPDATE {table} SET status=?,detail=? WHERE id=?',(item['state'],detail,ident))
            db.execute('INSERT OR REPLACE INTO config VALUES (?,?)',(Reminders.KEY,json.dumps(items)))
        # Legacy daily briefings still recur in the same reminder store.
        if item.get('kind')=='briefing' and not item.get('cloud'):
            zone=self.settings()['timezone'];today=in_zone(self.now(),zone).date()
            tomorrow=wall(today+timedelta(days=1),item['due'][11:16],zone)
            self.schedule(item['text'],tomorrow,kind='briefing',key=f"daily-local:{tomorrow.date()}")

    def snapshot(self, services, accounts):
        """Read in a worker; no mutation and no Maps calls."""
        settings=self.settings();now=in_zone(self.now(),settings['timezone']);result={}
        reads={'Google Calendar':(GoogleService.CALENDAR,lambda:services.calendar_events(
                   calendar_id=settings['calendar_id'],now=now.replace(hour=0,minute=0,second=0,microsecond=0),days=3)),
               'Google Tasks':(GoogleService.TASKS,lambda:services.tasks(task_list=settings['task_list'],now=now))}
        if not any(settings[k] for k in ('appointments_enabled','departure_enabled','briefing_enabled','evening_enabled')):
            reads.pop('Google Calendar')
        if not any(settings[k] for k in ('tasks_enabled','briefing_enabled','evening_enabled')):
            reads.pop('Google Tasks')
        if settings['email_enabled']:
            reads['Gmail']=(GoogleService.GMAIL,lambda:[services.message(x['id']) for x in services.messages(query=settings['email_query'],limit=10)])
        for source,(service,read) in reads.items():
            try:
                result[source]={'items':read(),'ok':True} if accounts.connected(service) else {'ok':False,'error':'Not connected'}
                if source == 'Google Tasks' and result[source]['ok']:
                    from core.task_priority import priority
                    result[source]['items'].sort(key=lambda task: priority(self.store, task.identifier), reverse=True)
            except Exception as error:
                result[source]={'ok':False,'error':redact(str(error))}
        return result

    def apply_snapshot(self, snapshot):
        settings=self.settings()
        if not settings['enabled']: return
        if self.zone_error():
            self.store.set('personal:last_sync_error', self.zone_error())
            return
        now=in_zone(self.now(),settings['timezone']);today=now.date();expiry=now.timestamp()+max(900,settings['sync_seconds']*3)
        self.store.set('personal:last_sync',dict(at=now.isoformat(),sources={k:v.get('error','OK') for k,v in snapshot.items()}))
        events=snapshot.get('Google Calendar',{});tasks=snapshot.get('Google Tasks',{})
        for source,data in snapshot.items():
            if not data.get('ok'): continue
            keys=set()
            def add(text,due,key,kind,link=''):
                keys.add(key);self.schedule(text,due,key=key,kind=kind,source=source,
                    source_link=link,cloud=True,expires=expiry)
            if source=='Google Calendar':
                for event in data['items']:
                    try: start=in_zone(datetime.fromisoformat(event.start.replace('Z','+00:00')),settings['timezone'])
                    except ValueError: continue
                    if start.timestamp()<=now.timestamp(): continue
                    key=f'appointment:{event.identifier}:{event.start}'
                    if settings['appointments_enabled']:
                        add(personal_language.notification('appointment', settings['language'],
                            title=event.title, time=start.strftime('%H:%M'),
                            location=event.location, link=event.meet_link),
                        start-timedelta(minutes=settings['appointment_minutes']),key,'appointment',event.meet_link)
                    route=self.store.get('personal:route:'+event.identifier,{})
                    if (settings['departure_enabled'] and route.get('event_start')==event.start and route.get('destination')==event.location
                            and route.get('expires',0)>now.timestamp() and route.get('seconds',0)>0):
                        add(personal_language.notification('departure', settings['language'],
                            title=event.title, minutes=round(route["seconds"]/60)),
                            start-timedelta(seconds=route['seconds']),f'departure:{event.identifier}:{event.start}',
                            'departure',event.meet_link)
            elif source=='Google Tasks':
                for task in data['items']:
                    if not task.due or task.status=='completed': continue
                    try:day=datetime.fromisoformat(task.due).date()
                    except ValueError:continue
                    if day<=today and settings['tasks_enabled']:
                        add(personal_language.notification('overdue' if day<today else 'deadline',
                            settings['language'], title=task_label(self.store, task, settings['language'])),
                            wall(today,settings['deadline_time'],settings['timezone']),
                            f'task:{task.identifier}:{today}', 'deadline', task.identifier)
            else:
                for message in data['items']:
                    add(personal_language.notification('email', settings['language'],
                            subject=message.get('subject', '(no subject)'), sender=message.get('from', '')),
                        now,f'email:{message["id"]}','email',message.get('source_link',message['id']))
            self.reconcile(source,keys)
        # Briefings require a successful snapshot, never call a failed sync "empty".
        if events.get('ok') and tasks.get('ok'):
            for kind,key,time_key in [('briefing','morning','morning_time'),('evening','evening','evening_time')]:
                if not settings[CATEGORY_FLAGS[kind]]:continue
                day=today+timedelta(days=1) if kind=='evening' else today
                selected=[e for e in events['items'] if e.start and in_zone(datetime.fromisoformat(e.start.replace('Z','+00:00')),settings['timezone']).date()==day]
                lines=[personal_language.notification('evening' if kind=='evening' else 'briefing',
                    settings['language'], appointments=len(selected))]
                lines += [personal_language.notification('briefing_line', settings['language'],
                    title=e.title,
                    time=in_zone(datetime.fromisoformat(e.start.replace("Z","+00:00")),settings['timezone']).strftime('%H:%M'))
                    for e in selected[:8]]
                lines += [personal_language.notification('pending', settings['language'], count=len(tasks["items"]))]
                lines += [task_label(self.store, task, settings['language']) for task in tasks['items'][:5]]
                if kind=='evening':
                    receipts=self.store.get('assistant:receipts',[]) or []
                    completed=sum(in_zone(datetime.fromtimestamp(r.get('at',0),timezone.utc),settings['timezone']).date()==today for r in receipts)
                    lines.append(personal_language.notification('verified', settings['language'], count=completed))
                self.schedule('\n'.join(lines),wall(today,settings[time_key],settings['timezone']),
                    key=f'{key}:{today}',kind=kind,source='Daily briefing',cloud=True,expires=expiry)
        # Wake alarms are entirely local and work without Google or the internet.
        self.ensure_wake()

    def ensure_wake(self):
        settings=self.settings()
        if not settings['enabled'] or not settings['wake_enabled']: return
        today=in_zone(self.now(),settings['timezone']).date()
        for day in (today,today+timedelta(days=1)):
            self.schedule(personal_language.notification('wake', settings['language']),
                          wall(day,settings['wake_time'],settings['timezone']),
                          key=f'wake:{day}',kind='alarm',source='Wake alarm')

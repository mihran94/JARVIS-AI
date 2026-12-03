"""Local task priority shared by spoken replies, summaries and reminders."""
def priority(store, identifier):
    try:
        value = store.get('personal:priority:' + identifier, 0)
        return 0 if isinstance(value, bool) else max(0, min(9, int(value or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def label(store, task, language='en'):
    value = priority(store, task.identifier)
    if not value:
        return task.title
    word = 'முன்னுரிமை' if language == 'ta' else 'munnurimai' if language == 'tanglish' else 'local priority'
    return f'{task.title} ({word} {value})'

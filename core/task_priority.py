"""Local task priority shared by spoken replies, summaries and reminders."""
def priority(store, identifier):
    try:
        return max(0, min(9, int(store.get('personal:priority:' + identifier, 0) or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def label(store, task, language='en'):
    value = priority(store, task.identifier)
    if not value:
        return task.title
    word = 'முன்னுரிமை' if language == 'ta' else 'munnurimai' if language == 'tanglish' else 'local priority'
    return f'{task.title} ({word} {value})'

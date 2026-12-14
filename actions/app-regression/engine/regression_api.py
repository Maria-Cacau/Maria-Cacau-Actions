"""What a scenario test file imports from the engine: the `scenario` marker."""


def scenario(start: str = 'launch', changes_settings: bool = False):
    """Declares how a test begins and what it leaves behind.

    start             'launch' needs a freshly started app. Any other name must be a key of STATES in the
                      app's states.py: its function puts an already open app back in that state, so the
                      app is not restarted between scenarios that begin the same way.
    changes_settings  the test alters something a reset cannot undo; the app is restarted after it.
    """
    def mark(function):
        function.start, function.changes_settings = start, changes_settings
        return function
    return mark

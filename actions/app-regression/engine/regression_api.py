"""What a scenario test file imports from the engine: the `scenario` marker."""


def scenario(start: str = 'launch', changes_settings: bool = False, environment=None):
    """Declares how a test begins and what it leaves behind.

    start             'launch' needs a freshly started app. Any other name must be a key of STATES in the
                      app's states.py: its function puts an already open app back in that state, so the
                      app is not restarted between scenarios that begin the same way.
    changes_settings  the test alters something a reset cannot undo; the app is restarted after it.
    environment       a function called right before the app is launched, that prepares the world the app runs in
                      (data folder, simulated services) and returns (the environment variables of the app process,
                      the text its status bar shows once it is ready). The app is always freshly launched.
    """
    def mark(function):
        function.start, function.changes_settings, function.environment = start, changes_settings, environment
        return function
    return mark

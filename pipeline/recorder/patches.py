"""Response rewriting for the recorder. impl.py reloads this module for every job and calls patch() for every
request the page makes to app.groundcover.com.

    patch(url, body, data, job) -> None      leave the response as the tenant sent it (live data)
                                -> object    send this JSON to the page instead

This default file changes nothing: the recording shows the tenant's live data. That is the default for a re-recorded
video, because groundcover's own data is what the client considers correct. To show an old video's data instead
(only when the user chose that, see the groundcover-motion skill), copy a video's own patches.py and data/ over this
file, e.g. examples/right-sized/. Never create, edit or delete anything in the tenant: rewrite responses here instead.
"""


def patch(url, body, data, job):
    return None

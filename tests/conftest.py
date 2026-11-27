"""Shared test setup."""
import gc

import pytest


@pytest.fixture(autouse=True, scope="session")
def qt_cleanup():
    """Tear down leftover Qt windows before Python exits. Left to Python's own exit
    cleanup, Qt objects can be freed in the wrong order and crash after the tests pass."""
    yield
    try:
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in app.topLevelWidgets():
        w.deleteLater()               # not close(): that would ask about unsaved changes
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    gc.collect()

"""Application pages shown in the main content area."""

from .about import AboutPage
from .configuration import ConfigurationPage
from .device import DevicePage
from .logs import LogsPage
from .passkeys import PasskeysPage
from .pin import PinPage
from .security import SecurityPage

__all__ = [
    "AboutPage",
    "ConfigurationPage",
    "DevicePage",
    "LogsPage",
    "PasskeysPage",
    "PinPage",
    "SecurityPage",
]

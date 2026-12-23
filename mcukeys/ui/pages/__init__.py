"""Application pages shown in the main content area."""

from .about import AboutPage
from .appearance import AppearancePage
from .configuration import ConfigurationPage
from .device import DevicePage
from .firmware import FirmwarePage
from .logs import LogsPage
from .passkeys import PasskeysPage
from .pin import PinPage
from .security import SecurityPage

__all__ = [
    "AboutPage",
    "AppearancePage",
    "ConfigurationPage",
    "DevicePage",
    "FirmwarePage",
    "LogsPage",
    "PasskeysPage",
    "PinPage",
    "SecurityPage",
]

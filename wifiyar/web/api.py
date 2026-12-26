"""API blueprint aggregator; paths and endpoint names are preserved."""
from flask import Blueprint
bp = Blueprint("api", __name__, url_prefix="/api/v1")
from .api_common import *
from .api_auth import *
from .api_catalog import *
from .api_commerce import *
from .api_customers import *
from .api_operations import *
from .api_reservations import *

__all__ = [name for name in globals() if not name.startswith('__')]

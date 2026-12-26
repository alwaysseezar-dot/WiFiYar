"""ADMIN blueprint aggregator; paths and endpoint names are preserved."""
from flask import Blueprint
bp = Blueprint("admin", __name__, url_prefix="/admin")
from .admin_common import *
from .admin_auth import *
from .admin_cafe import *
from .admin_commerce import *
from .admin_home import *
from .admin_operations import *

__all__ = [name for name in globals() if not name.startswith('__')]

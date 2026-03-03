"""
Logger for handler.
"""

import logging
import sys

from config import LOGLEVEL

log = logging.getLogger(__name__)
stdout = logging.StreamHandler(stream=sys.stdout)
fmt = logging.Formatter("%(levelname)s | %(asctime)s | %(message)s")
stdout.setFormatter(fmt)
log.addHandler(stdout)
log.setLevel(LOGLEVEL)

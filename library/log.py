# SPDX-License-Identifier: GPL-3.0-or-later
#
# turing-smart-screen-python - a Python system monitor and library for USB-C displays like Turing Smart Screen or XuanFang
# https://github.com/mathoudebine/turing-smart-screen-python/
#
# Copyright (C) 2021 Matthieu Houdebine (mathoudebine)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
# Modified in 2026 for STP Dashboard (see THIRD-PARTY.txt).

# Configure logging format
import locale
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from library.stp_paths import LOG

# use current locale for date/time formatting in logs
try:
    locale.setlocale(locale.LC_ALL, '')
except locale.Error:
    pass

handlers = [RotatingFileHandler(LOG, maxBytes=1000000, backupCount=1, encoding="utf-8")]  # 2 MB at most
if sys.stderr is not None:  # no console in the installed program
    handlers.append(logging.StreamHandler())
logging.basicConfig(format="%(asctime)s [%(levelname)s] %(message)s", handlers=handlers, datefmt='%x %X')

logger = logging.getLogger('turing')
logger.setLevel(logging.DEBUG if os.environ.get("STPDASH_DEBUG") else logging.INFO)

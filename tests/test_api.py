# SPDX-FileCopyrightText: 2026 DBV Technology LLC
# SPDX-License-Identifier: LGPL-3.0-or-later
""" test_api.py

API import / resolve test

@author: Colin Vincent
@company: DBV Technology, LLC
@date: 2026-07-27

"""

import dbv_edge


def test_public_api_exports():
    for name in dbv_edge.__all__:
        assert getattr(dbv_edge, name, None) is not None, name
    assert dbv_edge.__version__

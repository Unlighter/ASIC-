# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Single-site operator mutation catalogue.

import re

# Omit <= (also the Verilog assignment operator), part-select +: and
# arithmetic in declarations. Work on executable source before FORMAL.
edits = {"==": "!=", "!=": "==", "&&": "||", "||": "&&", "^": "|",
         "+": "-", "-": "+", ">=": "<", ">": "<=", "<": ">="}
operator = re.compile(r"==|!=|&&|\|\||\^|\+(?!:)|-|>=|(?<![<>])[<>](?![<>=])")


def candidates(text):
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("`ifdef FORMAL"):
            break
        code = line.partition("//")[0]
        for m in operator.finditer(code):
            yield i, m.start(), m.group(), edits[m.group()]

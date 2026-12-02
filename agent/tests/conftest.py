"""The tests run with no settings but the ones they make themselves.

`lecturer/agent.py` reads `agent/.env.local` when it is loaded, as a lecturer process
must. A test that loads it would bring this machine's own settings (which lessons
folder, which models) into every test after it: a test of untouched code then fails
here and passes elsewhere. So nothing is read from that file during the tests, and
settings already in the shell are put aside too. A test that needs one sets it.
"""

from __future__ import annotations

import os

import dotenv

# Before any test loads the lecturer, which takes `load_dotenv` by name.
dotenv.load_dotenv = lambda *_, **__: False  # type: ignore[assignment]

# (Not the tests' own switch: CH_RECORD_STATE, in `test_shared_state.py`.)
for _name in [name for name in os.environ if name.startswith("CH_") and name != "CH_RECORD_STATE"]:
    del os.environ[_name]

# The teacher would draw designed slides in a real Chrome to show the writer
# (`script/slide_pictures.py`). A test that wants that turns it on.
os.environ["CH_WRITER_SEES"] = "off"

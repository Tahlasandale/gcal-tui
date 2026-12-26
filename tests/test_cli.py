"""TDD tests for CLI modes."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from gcal_tui.cli import main

SAMPLE_ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
X-WR-CALNAME:Mon Agenda
BEGIN:VEVENT
UID:ev-1@test
DTSTART;TZID=Europe/Paris:20261226T170000
DTEND;TZID=Europe/Paris:20261226T181500
SUMMARY:Confession Rambouillet
LOCATION:Eglise Saint-Lubin
END:VEVENT
BEGIN:VEVENT
UID:ev-2@test
DTSTART;TZID=Europe/Paris:20261228T100000
DTEND;TZID=Europe/Paris:20261228T120000
SUMMARY:Maths : gros bloc
END:VEVENT
END:VCALENDAR
"""


class TestCli(unittest.TestCase):
    def test_cli_range_and_search_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            ics = Path(tmpdir) / "calendar.ics"
            ics.write_bytes(SAMPLE_ICS)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["--ics", str(ics), "--no-refresh", "--range", "2026-12-26", "2026-12-28"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("Confession Rambouillet", out)
            self.assertIn("Maths : gros bloc", out)

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(
                    [
                        "--ics",
                        str(ics),
                        "--no-refresh",
                        "--search",
                        "Maths",
                        "--anchor",
                        date(2026, 12, 26).isoformat(),
                    ]
                )
            self.assertEqual(rc2, 0)
            out2 = buf2.getvalue()
            self.assertIn("Maths : gros bloc", out2)
            self.assertNotIn("Confession Rambouillet", out2)


if __name__ == "__main__":
    unittest.main()

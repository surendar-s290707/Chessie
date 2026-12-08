"""Keep every test's database separate from local users' workspaces."""
import os
import tempfile
import unittest
from unittest.mock import patch

import workspace
import loading


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {'CHESSIE_DB_PATH': folder.name + '/workspaces.sqlite3'})
        env.start()
        self.addCleanup(env.stop)
        workspace.WORKSPACES.clear()
        loading.JOBS.clear()
        self.addCleanup(loading.JOBS.clear)

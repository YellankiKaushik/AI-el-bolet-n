"""Regressions for real Docker metadata observed during Linux acceptance."""

import ipaddress
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db
from tools import healthcheck
from tools.container_acceptance import unused_subnet


class TestDockerNetworkMetadata(unittest.TestCase):
    def test_null_builtin_network_config_and_existing_subnets(self):
        networks = [
            {"Name": "host", "IPAM": {"Config": None}},
            {"Name": "none", "IPAM": None},
            {"Name": "existing", "IPAM": {"Config": [{"Subnet": "172.28.0.0/24"}]}},
            {"Name": "ipv6", "IPAM": {"Config": [{"Subnet": "fd00::/64"}]}},
        ]
        self.assertEqual(unused_subnet(networks), ipaddress.ip_network("172.28.1.0/24"))


class TestImageHealthcheck(unittest.TestCase):
    def test_accepts_current_migrated_database_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            original_path = db.DB_PATH
            db.DB_PATH = Path(directory) / "health.db"
            try:
                db.init()
                with patch("socket.create_connection"):
                    self.assertEqual(healthcheck.main(), 0)
                with db.connect() as conn:
                    self.assertEqual(
                        conn.execute("PRAGMA user_version").fetchone()[0], db.SCHEMA_VERSION
                    )
            finally:
                db.DB_PATH = original_path

    def test_rejects_an_unmigrated_database_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            original_path = db.DB_PATH
            db.DB_PATH = Path(directory) / "health.db"
            try:
                db.init()
                with db.connect() as conn:
                    conn.execute("PRAGMA user_version=2")
                with patch("socket.create_connection"):
                    self.assertEqual(healthcheck.main(), 1)
            finally:
                db.DB_PATH = original_path

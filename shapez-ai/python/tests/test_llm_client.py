"""The LLM client must never send loopback requests through the system proxy."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from llm.client import LLMClient


class TestLoopbackDetection(unittest.TestCase):
    def test_loopback_hosts_are_recognised(self):
        for url in (
            "http://127.0.0.1:18088/v1",
            "http://localhost:18088/v1",
            "http://[::1]:18088/v1",
        ):
            self.assertTrue(LLMClient(base_url=url)._is_loopback_host(), url)

    def test_remote_hosts_are_not_loopback(self):
        for url in ("https://api.example.com/v1", "http://10.0.0.5:8080/v1"):
            self.assertFalse(LLMClient(base_url=url)._is_loopback_host(), url)

    def test_proxy_env_is_ignored_for_loopback_only(self):
        # A Windows box with NO_PROXY="...[::1]" makes httpx raise "Invalid port: ':1]'"
        # unless trust_env is disabled, so the local endpoint must bypass it.
        self.assertFalse(LLMClient(base_url="http://127.0.0.1:18088/v1")._trust_env())
        self.assertTrue(LLMClient(base_url="https://api.example.com/v1")._trust_env())


if __name__ == "__main__":
    unittest.main()
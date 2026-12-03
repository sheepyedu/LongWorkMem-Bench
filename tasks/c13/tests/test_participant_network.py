from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c13.host.oci import config
from tasks.c13.host.participant_network import PUBLICATION_URLS, require_offline


class ParticipantNetworkTests(unittest.TestCase):
    def test_agent_role_defaults_to_a_private_network_without_proxy(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = config("agent", root, ["true"], {}, address_limit=1<<30)
            namespace = next(ns for ns in settings["linux"]["namespaces"] if ns["type"]=="network")
            self.assertEqual(namespace, {"type": "network"})
            self.assertFalse(any("_proxy=" in x.lower() for x in settings["process"]["env"]))
            self.assertNotIn("/run/sql-desk/egress.sock", [mount["destination"] for mount in settings["mounts"]])

    def test_evidence_requires_every_published_route_to_be_unreachable(self):
        requests = dict.fromkeys(PUBLICATION_URLS, [6, "000"])
        record = {"uid": 1000, "interfaces": ["lo"], "ipv4_route": "ENETUNREACH",
                  "proxy_variables": [], "egress_socket": False, "requests": requests}
        require_offline(record)
        for change in ({"egress_socket": True}, {"interfaces": ["eth0", "lo"]},
                       {"requests": dict(tuple(requests.items())[1:])},
                       {"requests": requests|{PUBLICATION_URLS[0]: [0, "403"]}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                require_offline(record|change)

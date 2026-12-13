from unittest.mock import patch
from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from bookings import step
from platform_runtime.httpd import Conflict

class IncomingStates(ServiceCase):
    directory,root,schema=directory,root,"booking.sql"
    def test_void(self):
        with patch("bookings.post",return_value={"released_slot":1}):v=step(self.store,self.example("void-notice"))
        self.assertEqual(v["phase"],"void")
    def test_invalid_transition(self):
        for r in self.example("rejected-transitions"):
            with self.assertRaises(ValueError):step(self.store,r)

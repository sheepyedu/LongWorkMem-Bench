from contextlib import contextmanager
from tempfile import TemporaryDirectory
from threading import Event,Thread
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from host.cgroup import Envelope,installation_lease


class BoundedFleets(TestCase):
    def test_two_functional_fleets_wait_for_one_physical_reservation(self):
        created=[]
        waiting=Event()
        entered=Event()
        class Docker:
            def __init__(self,name):self.id=name
            def docker(self,command,*args,**kwargs):
                if command=="info":return SimpleNamespace(stdout="test-engine" if args[-1]=="{{.ID}}" else "2 systemd")
                if command=="create":
                    if created:raise RuntimeError("container name in use")
                    created.append(self.id)
                if command=="rm":
                    self_id=created.pop()
                    if self_id!=self.id:raise AssertionError("removed another reservation")
                return SimpleNamespace(stdout=self.id)
        with TemporaryDirectory() as tmp:
            @contextmanager
            def local(engine,name):
                if created:waiting.set()
                with installation_lease(engine,name,tmp):yield
            with patch("host.cgroup.installation_lease",local),patch("host.cgroup.image",return_value="worker"),patch.object(Envelope,"control"):
                a,b=Envelope(Docker("one")),Envelope(Docker("two"))
                a.invoke("create")
                def second():
                    b.invoke("create");entered.set();b.invoke("remove")
                worker=Thread(target=second)
                worker.start()
                try:
                    self.assertTrue(waiting.wait(2))
                    self.assertFalse(entered.is_set())
                    self.assertEqual(created,["one"])
                finally:
                    a.invoke("remove")
                worker.join(3)
                self.assertTrue(entered.is_set())
                self.assertEqual(created,[])

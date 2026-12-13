"""Run the X11 regression inside the existing G2 display image."""

from types import SimpleNamespace
import unittest

try:
    from Xlib import X, display
except ModuleNotFoundError:
    display = None


@unittest.skipUnless(display, "requires the G2 X11 image")
class DesktopTests(unittest.TestCase):
    def test_destroyed_child_does_not_hide_live_window(self):
        from tasks.g.g2.native.display import Display

        driver = Display(217)
        self.addCleanup(driver.close)
        client = display.Display(driver.name)
        self.addCleanup(client.close)
        host = client.screen().root

        def mapped():
            window = host.create_window(0, 0, 200, 200, 0, X.CopyFromParent, X.InputOutput, X.CopyFromParent)
            window.map()
            client.sync()
            return window

        active, transient = mapped(), mapped()
        snapshot = driver.root.query_tree()
        transient.destroy()
        client.sync()
        driver.root = SimpleNamespace(query_tree=lambda: snapshot)
        self.assertEqual(driver.window().id, active.id)
        active.destroy()
        client.sync()
        with self.assertRaisesRegex(RuntimeError, "no mapped window"):
            driver.window()

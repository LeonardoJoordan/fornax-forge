"""O programa compilado não pode prender os geradores e os editores já usados."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import gc
import sys
import unittest
from unittest.mock import patch
import weakref

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QThread
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from core import compiled_slots
from features.workspace.main_window import MainWindow


class CompiledMethod:
    """Imita o método ligado do Nuitka, que expõe ``im_func`` e ``im_self``."""

    def __init__(self, function, receiver):
        self.im_func, self.im_self = function, receiver


class Receiver:
    def changed(self):
        pass


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.held = []
        self.enterContext(patch.object(compiled_slots, '_held_methods', return_value=self.held))

    def test_receiver_is_freed_and_one_function_reference_per_connection_stays(self):
        function = Receiver.changed
        before = sys.getrefcount(function)
        receivers = [Receiver() for _ in range(5)]
        alive = [weakref.ref(receiver) for receiver in receivers]
        self.held.extend(CompiledMethod(function, receiver) for receiver in receivers)
        del receivers
        gc.collect()
        self.assertTrue(all(ref() is not None for ref in alive))
        self.assertEqual(compiled_slots.release_connected_objects(), 5)
        gc.collect()
        self.assertTrue(all(ref() is None for ref in alive))
        # A lista compensa um erro de contagem do PySide: nada pode sair dela.
        self.assertEqual(self.held, [function] * 5)
        self.assertEqual(sys.getrefcount(function), before + 5)

    def test_repeating_does_not_touch_what_was_already_released(self):
        self.held.append(CompiledMethod(Receiver.changed, Receiver()))
        self.assertEqual(compiled_slots.release_connected_objects(), 1)
        self.assertEqual(compiled_slots.release_connected_objects(), 0)
        self.assertEqual(self.held, [Receiver.changed])


class SourceTest(unittest.TestCase):
    def test_has_no_effect_outside_the_compiled_program(self):
        self.assertIsNone(compiled_slots._held_methods())
        self.assertEqual(compiled_slots.release_connected_objects(), 0)

    def test_reads_the_list_of_the_compiled_program(self):
        held = [CompiledMethod(Receiver.changed, None)]
        scope = {'_protected': held}
        exec('def connect(self, slot, type=None): pass', scope)
        replacement = type('SignalInstance', (), {'connect': scope['connect']})
        with patch.object(compiled_slots, 'SignalInstance', replacement):
            self.assertIs(compiled_slots._held_methods(), held)


class SlowThread(QThread):
    def run(self):
        QThread.msleep(150)


class ReplaceManagerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QObject()
        self.window.manager = None
        self.addCleanup(self.window.deleteLater)

    def replace(self, worker):
        MainWindow._replace_manager(self.window, worker)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_previous_generator_waits_for_its_threads_and_is_destroyed(self):
        first = QObject(self.window)
        first.workers = [SlowThread(), SlowThread()]
        self.replace(first)
        self.assertIs(self.window.manager, first)
        threads = first.workers
        for thread in threads:
            thread.start()
        second = QObject(self.window)
        self.replace(second)
        self.assertTrue(all(thread.isFinished() for thread in threads))
        self.assertFalse(isValid(first))
        self.assertIs(self.window.manager, second)

    def test_previous_generator_that_is_itself_a_thread_is_destroyed(self):
        worker = SlowThread(self.window)
        self.replace(worker)
        worker.start()
        self.replace(QObject(self.window))
        self.assertFalse(isValid(worker))


if __name__ == '__main__':
    unittest.main()

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from deckdrive.hardware import DEFAULT_MOTORS, validate_motors, export_sketch, load_layout, save_layout
from deckdrive.input_map import InputMap
import test_gui

class HardwareTests(unittest.TestCase):
    def test_add_remove_roundtrip_and_export_channels(self):
        with TemporaryDirectory() as d:
            motors=[dict(m) for m in DEFAULT_MOTORS]+[dict(name='Rear left',pin=27,channel=0)]
            path=Path(d)/'wiring.json';save_layout(path,motors)
            self.assertEqual(load_layout(path),motors)
            sketch=export_sketch(motors)
            self.assertIn('MOTOR_PINS[MOTOR_COUNT] = {25, 26, 27}',sketch)
            self.assertIn('MOTOR_CHANNELS[MOTOR_COUNT] = {0, 1, 0}',sketch)
            self.assertNotIn('@COUNT@',sketch)
            save_layout(path,motors[1:]);self.assertEqual(len(load_layout(path)),2)

    def test_invalid_gpio_conflicts_channels_counts(self):
        for motors in ([],[dict(name='Bad',pin=6,channel=0)],
                       [dict(name='Bad',pin=34,channel=0)],
                       [dict(name='Bad',pin=25,channel=2)],
                       [dict(m) for m in DEFAULT_MOTORS]+[dict(name='Conflict',pin=25,channel=0)]):
            with self.assertRaises(ValueError): validate_motors(motors)

    def test_names_cannot_inject_into_export(self):
        sketch=export_sketch([dict(name='"; dangerous_name(); //',pin=25,channel=0)])
        self.assertNotIn('dangerous_name',sketch)
        self.assertIn('CHANGE_ME',sketch)

    def test_bad_file_not_overwritten_on_load(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'wiring.json';path.write_text('broken')
            with self.assertRaises(ValueError): load_layout(path)
            self.assertEqual(path.read_text(),'broken')

class InputMapTests(unittest.TestCase):
    def test_learn_new_press_and_device_separation(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'input.json';m=InputMap(path);m.select('controller1')
            m.update([0]);m.learn('A');m.update([0]);self.assertEqual(m.mapping,{})
            m.update([]);m.update([0]);self.assertEqual(m.mapping,{'A':0})
            m.select('controller2');self.assertEqual(m.mapping,{})
            m.select(None);self.assertIsNone(m.waiting)
            restored=InputMap(path);restored.select('controller1');self.assertEqual(restored.mapping,{'A':0})

    def test_ambiguous_press_not_learned(self):
        with TemporaryDirectory() as d:
            m=InputMap(Path(d)/'input.json');m.select('pad');m.learn('X');m.update([0,1])
            self.assertEqual(m.mapping,{})

    def test_reassign_removes_duplicate_physical_label(self):
        with TemporaryDirectory() as d:
            m=InputMap(Path(d)/'input.json');m.select('pad');m.learn('A');m.update([0])
            m.update([]);m.learn('B');m.update([0]);self.assertEqual(m.mapping,{'B':0})

class BuilderGuiTests(unittest.TestCase):
    setUpClass=classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp=test_gui.GuiTests.setUp
    tearDown=test_gui.GuiTests.tearDown

    def test_wiring_conflict_blocks_save(self):
        from deckdrive.wiring_ui import WiringDialog
        w=WiringDialog(self.window);w.add_motor()
        pin=w.table.cellWidget(2,1);pin.setCurrentIndex(pin.findData(25))
        w.save();self.assertFalse(w.path.exists());self.assertIn('unused',w.message.text())
        pin.setCurrentIndex(pin.findData(27));w.save();self.assertEqual(len(load_layout(w.path)),3)
        w.close()

    def test_live_diagram_clears_on_disconnect(self):
        w=self.window;w.input.axes=(.5,-.5);w.tick()
        self.assertEqual(w.deck_diagram.axes,[.5,-.5])
        w.input.missing=True;w.tick()
        self.assertEqual(w.deck_diagram.axes,[]);self.assertEqual(w.deck_diagram.buttons,[])
        self.assertFalse(w.drive.armed)

    def test_identity_failure_disarms_and_clears_map(self):
        w = self.window
        def fail():
            raise RuntimeError('Controller removed during identity read')
        w.input.identity = fail
        w.drive.armed = True
        w.tick()
        self.assertFalse(w.input_ok)
        self.assertFalse(w.drive.armed)
        self.assertEqual(w.deck_diagram.axes, [])

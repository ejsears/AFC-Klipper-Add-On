# Unit tests for extras/AFC_hotend_changer.py

from __future__ import annotations

from configparser import Error as ConfigError
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from extras.AFC_hotend_changer import AfcHotendChanger
from extras.AFC_Toolchanger import AfcToolchanger
from extras.AFC_utils import DETECT_PRESENT
from tests.test_AFC_Toolchanger import _make_config_for_init, _make_native_tool


def _make_hotend_changer(values=None, motor=None):
    """Build a real AfcHotendChanger through its own __init__. `motor` is registered as the
    klipper extruder named by `extruder_motor`, a stepper mock is used when it is not given."""
    config = _make_config_for_init(values=values)
    unit = AfcHotendChanger(config)
    if motor is None:
        motor = SimpleNamespace(extruder_stepper=MagicMock())
    unit.printer._objects[unit.motor_extruder_name] = motor
    return unit


class TestAfcHotendChangerInit:
    def test_is_a_toolchanger_unit(self):
        unit = AfcHotendChanger(_make_config_for_init())
        assert isinstance(unit, AfcToolchanger)

    def test_motor_extruder_defaults_to_extruder(self):
        unit = AfcHotendChanger(_make_config_for_init())
        assert unit.motor_extruder_name == "extruder"

    def test_motor_extruder_uses_config_value(self):
        config = _make_config_for_init(values={"extruder_motor": "extruder2"})
        unit = AfcHotendChanger(config)
        assert unit.motor_extruder_name == "extruder2"

    def test_motor_stepper_is_not_set_before_ready(self):
        unit = AfcHotendChanger(_make_config_for_init())
        assert unit.motor_stepper is None


class TestAfcHotendChangerHandleReady:
    def test_stepper_of_the_motor_extruder_is_stored(self):
        stepper = MagicMock()
        unit = _make_hotend_changer(motor=SimpleNamespace(extruder_stepper=stepper))
        unit.handle_ready()
        assert unit.motor_stepper is stepper

    def test_custom_motor_extruder_is_the_one_looked_up(self):
        stepper = MagicMock()
        unit = _make_hotend_changer(values={"extruder_motor": "extruder1"},
                                    motor=SimpleNamespace(extruder_stepper=stepper))
        unit.printer._objects["extruder"] = SimpleNamespace(extruder_stepper=MagicMock())
        unit.handle_ready()
        assert unit.motor_stepper is stepper

    def test_missing_motor_extruder_raises(self):
        config = _make_config_for_init(values={"extruder_motor": "extruder9"})
        unit = AfcHotendChanger(config)
        with pytest.raises(ConfigError) as exc:
            unit.handle_ready()
        assert str(exc.value) == ("[AFC_Toolchanger my_tc] extruder_motor 'extruder9' "
                                  "is not a configured extruder.")
        assert unit.motor_stepper is None
        unit.gcode_move.set_move_transform.assert_not_called()

    def test_motor_extruder_without_stepper_raises(self):
        unit = _make_hotend_changer(motor=SimpleNamespace(extruder_stepper=None))
        with pytest.raises(ConfigError) as exc:
            unit.handle_ready()
        assert str(exc.value) == ("[AFC_Toolchanger my_tc] extruder_motor 'extruder' has no "
                                  "stepper. Set step_pin, dir_pin and rotation_distance in "
                                  "that extruder section.")
        assert unit.motor_stepper is None
        unit.gcode_move.set_move_transform.assert_not_called()

    def test_base_class_ready_runs_after_the_motor_is_found(self):
        stepper = MagicMock()
        unit = _make_hotend_changer(motor=SimpleNamespace(extruder_stepper=stepper))
        ext = _make_native_tool(unit, "e1", "extruder1", 1, detect_state=DETECT_PRESENT)
        ext.fan_name = None
        unit.handle_ready()
        # Adopting the tool mounted at startup moves the motor, so it must already be known
        assert unit.active_tool is ext
        stepper.sync_to_extruder.assert_called_once_with("extruder1")
        unit.gcode_move.set_move_transform.assert_called_once_with(unit.transform, force=True)


class TestAfcHotendChangerSetActiveTool:
    def _setup(self):
        stepper = MagicMock()
        unit = _make_hotend_changer(motor=SimpleNamespace(extruder_stepper=stepper))
        unit.motor_stepper = stepper
        return unit, stepper

    def test_tool_becomes_active_and_motor_follows_its_extruder(self):
        unit, stepper = self._setup()
        ext = _make_native_tool(unit, "e1", "extruder1", 1)
        unit._set_active_tool(ext)
        assert unit.active_tool is ext
        stepper.sync_to_extruder.assert_called_once_with("extruder1")

    def test_motor_follows_each_new_tool(self):
        unit, stepper = self._setup()
        first = _make_native_tool(unit, "e0", "extruder", 0)
        second = _make_native_tool(unit, "e1", "extruder1", 1)
        unit._set_active_tool(first)
        unit._set_active_tool(second)
        assert [c.args for c in stepper.sync_to_extruder.call_args_list] == [
            ("extruder",), ("extruder1",)]
        assert unit.active_tool is second

    def test_no_tool_clears_active_tool_and_leaves_the_motor_alone(self):
        unit, stepper = self._setup()
        unit.active_tool = _make_native_tool(unit, "e1", "extruder1", 1)
        unit._set_active_tool(None)
        assert unit.active_tool is None
        stepper.sync_to_extruder.assert_not_called()

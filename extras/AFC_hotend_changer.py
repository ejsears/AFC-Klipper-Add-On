# AFCProject Automated Filament Changer Software
#
# Copyright (C) 2026 AFCProject
#
# This file may be distributed under the terms of the GNU GPLv3 license.

# Toolchanger unit for a hotend changer, used for `[AFC_Toolchanger]` with
# `backend: hotend_changer`. Every hotend has its own heater and sensor, so each tool is a
# separate klipper `[extruder]`. One motor on the toolhead pushes the filament for all of them.
# That motor lives in one extruder section, and this unit moves it onto the motion queue of
# whichever hotend is mounted.

from __future__ import annotations

from configparser import Error as error
from typing import TYPE_CHECKING, Any, Optional

from extras.AFC_Toolchanger import AfcToolchanger

if TYPE_CHECKING:
    from configfile import ConfigWrapper
    from extras.AFC_extruder import AFCExtruder

# Klipper extruder section that owns the shared motor
DEFAULT_MOTOR_EXTRUDER = "extruder"


class AfcHotendChanger(AfcToolchanger):
    """
    Toolchanger unit where all hotends share the motor of one extruder.
    """

    def __init__(self, config: ConfigWrapper) -> None:
        """
        :param config: AFC_Toolchanger config section
        """
        super().__init__(config)
        # Klipper extruder that has the stepper pins for the shared motor
        self.motor_extruder_name: str = config.get("extruder_motor", DEFAULT_MOTOR_EXTRUDER)
        self.motor_stepper: Any = None

    def handle_ready(self) -> None:
        """
        Finds the shared motor before the base class adopts a tool detected at startup, since
        adopting a tool moves the motor onto it.
        """
        motor_extruder = self.printer.lookup_object(self.motor_extruder_name, None)
        if motor_extruder is None:
            error_str = (f"[AFC_Toolchanger {self.name}] extruder_motor "
                         f"'{self.motor_extruder_name}' is not a configured extruder.")
            raise error(error_str)

        stepper = getattr(motor_extruder, "extruder_stepper", None)
        if stepper is None:
            error_str = (f"[AFC_Toolchanger {self.name}] extruder_motor "
                         f"'{self.motor_extruder_name}' has no stepper. Set step_pin, dir_pin "
                         "and rotation_distance in that extruder section.")
            raise error(error_str)

        self.motor_stepper = stepper
        super().handle_ready()

    def _set_active_tool(self, tool: Optional[AFCExtruder]) -> None:
        """
        Records the mounted tool and moves the shared motor onto its extruder. The motor is
        left where it is when no tool is mounted.

        :param tool: Tool now mounted, None if no tool is mounted
        """
        super()._set_active_tool(tool)
        if tool is None:
            return
        self.motor_stepper.sync_to_extruder(tool.th_extruder_name)

import ctypes
import mmap
import struct
from threading import Condition, Lock, Thread
import time
from typing import Dict, Optional, Tuple

from acs.shared_memory.ac import cars
from acs.shared_memory.ac.graphics import GraphicsSharedMemory
from acs.shared_memory.ac.physics import PhysicsSharedMemory
from loguru import logger


class AssettoCorsaData:
    """
    Copies Assetto Corsa's shared memory each time the game rewrites either page, and wakes
        anyone waiting in `wait_for_update`. The physics page is rewritten every physics step
        (333 Hz) and the graphics page more often still (about 530 times a second on a 60 fps
        capture, so it does not mark drawn frames), so every physics step reaches the clients
        whatever the frame rate.

        It polls both packet ids and yields with `time.sleep(0)` between polls rather than
        sleeping for a set time: under Wine a short timed sleep can stretch to the ~15 ms Windows
        timer tick partway through a session, which made the state lag the image capture.

        The car table published by the AARKCars Lua app (`acs.shared_memory.ac.cars`) is copied
        straight after the graphics page, so both describe the same update. The app writes it once
        per drawn frame, so it can trail the graphics page by up to a frame. Opening the shared
        memory creates it if the app has not yet, and it reads as empty until the app writes to it.
    """

    def __init__(self):
        self._physics_memory_map = mmap.mmap(
            -1,
            ctypes.sizeof(PhysicsSharedMemory) + ctypes.sizeof(ctypes.c_int),
            "Local\\acpmf_physics",
            access=mmap.ACCESS_READ,
        )
        self._graphics_memory_map = mmap.mmap(
            -1,
            ctypes.sizeof(GraphicsSharedMemory) + ctypes.sizeof(ctypes.c_int),
            "Local\\acpmf_graphics",
            access=mmap.ACCESS_READ,
        )
        self._cars_memory_map = mmap.mmap(-1, cars.TABLE_BYTES, cars.MEMORY_NAME)
        self._unpack_int = struct.Struct("i").unpack
        self.update_lock = Lock()
        self._new_update = Condition(self.update_lock)
        self._update()
        self.update_thread = Thread(target=self._run, daemon=True)
        self.update_thread.start()

    def _run(self):
        while True:
            if self._peek_packet_ids() == self.packet_ids:
                time.sleep(0)
                continue
            self._update()

    @property
    def packet_ids(self) -> Tuple[int, int]:
        return self.physics_packet_id, self.graphics_packet_id

    def _peek_packet_ids(self) -> Tuple[int, int]:
        return (
            self._peek_packet_id(self._physics_memory_map),
            self._peek_packet_id(self._graphics_memory_map),
        )

    def _peek_packet_id(self, memory_map: mmap.mmap) -> int:
        memory_map.seek(0)
        return self._unpack_int(memory_map.read(ctypes.sizeof(ctypes.c_int)))[0]

    def _update(self):
        self._reset_buffer_positions()
        self._read_from_buffers()

    def _reset_buffer_positions(self):
        self._physics_memory_map.seek(0)
        self._graphics_memory_map.seek(0)
        self._cars_memory_map.seek(0)

    def _read_from_buffers(self):
        graphics_bytes = read_memory(self._graphics_memory_map, GraphicsSharedMemory)
        car_table = cars.trim(self._cars_memory_map.read(cars.TABLE_BYTES))
        physics_bytes = read_memory(self._physics_memory_map, PhysicsSharedMemory)
        with self.update_lock:
            self.graphics_packet_id = self._unpack_int(graphics_bytes[0])[0]
            self.physics_packet_id = self._unpack_int(physics_bytes[0])[0]
            self.combined_byte_string = graphics_bytes[1] + physics_bytes[1]
            self.car_table = car_table
            self._new_update.notify_all()

    @property
    def game_state(self) -> Dict:
        with self.update_lock:
            game_state = {"physics_packet_id": self.physics_packet_id}
            game_state["graphics_packet_id"] = self.graphics_packet_id
            game_state["state"] = self.combined_byte_string
            game_state["cars"] = self.car_table
        return game_state

    def wait_for_update(
        self, last_packet_ids: Tuple[int, int], timeout_s: float
    ) -> Optional[Dict]:
        """
        Blocks until a state with packet ids other than `last_packet_ids` (physics, graphics) has
        been copied and returns it, or returns None if none arrives within `timeout_s`.
        """
        with self._new_update:
            is_new = self._new_update.wait_for(
                lambda: self.packet_ids != last_packet_ids, timeout_s
            )
            if not is_new:
                return None
            return {
                "physics_packet_id": self.physics_packet_id,
                "graphics_packet_id": self.graphics_packet_id,
                "state": self.combined_byte_string,
                "cars": self.car_table,
            }


def read_memory(mmap: mmap.mmap, shared_memory_struct: ctypes.Structure) -> bytes:
    packet_id = mmap.read(ctypes.sizeof(ctypes.c_int))
    return packet_id, mmap.read(ctypes.sizeof(shared_memory_struct))


# Small test loop for debugging
def main():
    acd = AssettoCorsaData()
    time.sleep(1)
    while True:
        logger.info(f"Physics Packet ID: {acd.physics_packet_id}")
        logger.info(f"Graphics Packet ID: {acd.graphics_packet_id}")
        time.sleep(10)


if __name__ == "__main__":
    main()

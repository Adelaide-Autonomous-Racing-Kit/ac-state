import ctypes
import mmap
import struct
from threading import Condition, Lock, Thread
import time
from typing import Dict, Optional

from acs.shared_memory.ac.graphics import GraphicsSharedMemory
from acs.shared_memory.ac.physics import PhysicsSharedMemory
from loguru import logger


class AssettoCorsaData:
    """
    Copies Assetto Corsa's shared memory each time the game draws a frame, which is when it
        rewrites the graphics page, and wakes anyone waiting in `wait_for_frame`.

        It polls the graphics packet id and yields with `time.sleep(0)` between polls rather than
        sleeping for a set time: under Wine a short timed sleep can stretch to the ~15 ms Windows
        timer tick partway through a session, which made the state lag the 60 fps capture.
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
        self._unpack_int = struct.Struct("i").unpack
        self.update_lock = Lock()
        self._new_frame = Condition(self.update_lock)
        self._update()
        self.update_thread = Thread(target=self._run, daemon=True)
        self.update_thread.start()

    def _run(self):
        while True:
            if self._peek_graphics_packet_id() == self.graphics_packet_id:
                time.sleep(0)
                continue
            self._update()

    def _peek_graphics_packet_id(self) -> int:
        self._graphics_memory_map.seek(0)
        return self._unpack_int(
            self._graphics_memory_map.read(ctypes.sizeof(ctypes.c_int))
        )[0]

    def _update(self):
        self._reset_buffer_positions()
        self._read_from_buffers()

    def _reset_buffer_positions(self):
        self._physics_memory_map.seek(0)
        self._graphics_memory_map.seek(0)

    def _read_from_buffers(self):
        graphics_bytes = read_memory(self._graphics_memory_map, GraphicsSharedMemory)
        physics_bytes = read_memory(self._physics_memory_map, PhysicsSharedMemory)
        with self.update_lock:
            self.graphics_packet_id = self._unpack_int(graphics_bytes[0])[0]
            self.physics_packet_id = self._unpack_int(physics_bytes[0])[0]
            self.combined_byte_string = graphics_bytes[1] + physics_bytes[1]
            self._new_frame.notify_all()

    @property
    def game_state(self) -> Dict:
        with self.update_lock:
            game_state = {"physics_packet_id": self.physics_packet_id}
            game_state["graphics_packet_id"] = self.graphics_packet_id
            game_state["state"] = self.combined_byte_string
        return game_state

    def wait_for_frame(
        self, last_graphics_packet_id: int, timeout_s: float
    ) -> Optional[Dict]:
        """
        Blocks until a frame newer than `last_graphics_packet_id` has been copied and returns its
        state, or returns None if none arrives within `timeout_s`.
        """
        with self._new_frame:
            is_new = self._new_frame.wait_for(
                lambda: self.graphics_packet_id != last_graphics_packet_id, timeout_s
            )
            if not is_new:
                return None
            return {
                "physics_packet_id": self.physics_packet_id,
                "graphics_packet_id": self.graphics_packet_id,
                "state": self.combined_byte_string,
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

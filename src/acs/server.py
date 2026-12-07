from multiprocessing.connection import Listener
import socket
from threading import Thread
from typing import Dict

from acs.scraper import AssettoCorsaData
from loguru import logger

ADDRESS = "localhost"
PORT = 6002
UPDATE_WAIT_TIMEOUT_S = 1.0


class StateServer:
    """
    Socket server that sends game state updates to StateClients
        The underlying `AssettoCorsaData` class continually scrapes
        the game state from memory and if an update step has occurred
        the new state is sent to all clients connected. Each sender blocks until the scraper
        signals an update rather than polling: under Wine a spinning sender holds the
        interpreter lock long enough to starve the scraper, and a sleeping one can oversleep.

    """

    def __init__(self):
        self.assetto_corsa_data = AssettoCorsaData()
        self.listener = Listener((ADDRESS, PORT))
        self.__set_socket_options()
        self.is_running = True
        logger.info(f"State server created, listing on {ADDRESS}:{PORT}")

    def send_state(self, connection: socket):
        """
        Sends a state each time the game updates its shared memory, so every physics step
        reaches the client and state modelled from the simulated IMU can be updated between
        frames independent of the frame rate. Updates are marked by the physics and graphics
        packet ids;
        the lap clock is not used, as with Custom Shaders Patch at night it can hold still while
        the car keeps moving.
        """
        last_packet_ids = (-1, -1)
        is_connected = True
        while is_connected:
            game_state = self.assetto_corsa_data.wait_for_update(
                last_packet_ids, UPDATE_WAIT_TIMEOUT_S
            )
            if game_state is None:
                continue
            is_connected = self._send_state(connection, game_state)
            last_packet_ids = (
                game_state["physics_packet_id"],
                game_state["graphics_packet_id"],
            )

    def _send_state(self, connection: socket, game_state: Dict) -> bool:
        is_sent = False
        try:
            connection.send(game_state)
            is_sent = True
        except Exception as e:
            connection.close()
        return is_sent

    def run(self):
        while self.is_running:
            connection = self.listener.accept()
            worker = Thread(target=self.send_state, args=[connection], daemon=True)
            worker.start()

    def __set_socket_options(self):
        """
        Connections accepted from the listener inherit its options. TCP_NODELAY sends each state as
        soon as it is written: with Nagle's algorithm on, the small writes that make up a message
        wait on the client's delayed acknowledgement, and states arrive in bursts roughly every
        40 ms instead of as they are produced.
        """
        listener_socket = self.listener._listener._socket
        listener_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener_socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


if __name__ == "__main__":
    try:
        state_server = StateServer()
        state_server.run()
    except Exception as e:
        logger.info(e)

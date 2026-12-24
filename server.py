import socket
import threading
import time
import json

from game import MatchState, load_settings, send_json


class TableTennisServer:
    def __init__(self, host, port, winning_score):
        self.host = host
        self.port = port
        self.match = MatchState(winning_score)
        self.clients = {}
        self.running = True
        self.clients_lock = threading.Lock()
        self.match_lock = threading.Lock()
        self.ready = threading.Event()
        self.error = None

    def start(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind((self.host, self.port))
                listener.listen(2)
                listener.settimeout(0.5)
            except OSError as error:
                self.error = error
                self.ready.set()
                return
            self.ready.set()
            print("Server listening on {}:{}".format(self.host, self.port), flush=True)

            threading.Thread(
                target=self.accept_clients,
                args=(listener,),
                daemon=True
            ).start()

            previous = time.perf_counter()
            while self.running:
                now = time.perf_counter()
                dt = min(now - previous, 0.1)
                previous = now

                with self.clients_lock:
                    client_count = len(self.clients)
                with self.match_lock:
                    if client_count == 2:
                        self.match.update(dt)
                    snapshot = self.match.snapshot()
                self.broadcast(snapshot)

                time.sleep(max(0, (1 / 60) - (time.perf_counter() - now)))

    def accept_clients(self, listener):
        while self.running:
            with self.clients_lock:
                client_count = len(self.clients)
            if client_count >= 2:
                time.sleep(0.01)
                continue
            try:
                connection, address = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with self.clients_lock:
                side = "left" if "left" not in self.clients else "right"
            try:
                send_json(connection, {"type": "assigned", "side": side})
            except (BrokenPipeError, ConnectionResetError, OSError):
                connection.close()
                continue

            with self.clients_lock:
                self.clients[side] = connection
            threading.Thread(
                target=self.handle_client,
                args=(connection, side),
                daemon=True
            ).start()
            print("{} player connected from {}".format(side, address))

    def handle_client(self, connection, side):
        buffer = b""
        try:
            while self.running:
                data = connection.recv(4096)
                if not data:
                    break
                buffer += data
                lines = buffer.split(b"\n")
                buffer = lines[-1]
                for line in lines[:-1]:
                    if not line:
                        continue
                    message = json.loads(line.decode("utf-8"))
                    if not isinstance(message, dict):
                        break
                    if message.get("type") == "input":
                        raw_direction = message.get("direction", 0)
                        if isinstance(raw_direction, (dict, list)):
                            continue
                        try:
                            direction = int(raw_direction)
                        except (TypeError, ValueError):
                            continue
                        direction = max(-1, min(1, direction))
                        with self.match_lock:
                            self.match.inputs[side] = direction
                    elif message.get("type") == "reset":
                        with self.match_lock:
                            self.match.reset_match()
                    elif message.get("type") == "skin":
                        side = message.get("side")
                        color = message.get("color")
                        if side in ("left", "right"):
                            with self.match_lock:
                                self.match.set_paddle_color(side, color)
        except (ConnectionError, ValueError, json.JSONDecodeError):
            pass
        finally:
            with self.match_lock:
                self.match.inputs[side] = 0
            with self.clients_lock:
                if self.clients.get(side) is connection:
                    self.clients.pop(side, None)
            connection.close()

    def broadcast(self, payload):
        with self.clients_lock:
            clients = list(self.clients.items())
        for side, connection in clients:
            try:
                send_json(connection, payload)
            except (BrokenPipeError, ConnectionResetError, OSError):
                with self.clients_lock:
                    if self.clients.get(side) is connection:
                        self.clients.pop(side, None)
                connection.close()


if __name__ == "__main__":
    settings = load_settings()
    TableTennisServer(
        settings["server_host"],
        int(settings["server_port"]),
        int(settings["winning_score"])
    ).start()
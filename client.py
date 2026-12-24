import socket
import threading
import math
import struct

import pygame

from game import (
    WIDTH, HEIGHT, BALL_SIZE, PADDLE_WIDTH, PADDLE_HEIGHT,
    BALL_IMAGE_PATH, MUSIC_PATH, load_settings, receive_json_lines, send_json
)


class TableTennisClient:
    def __init__(self, host, port):
        pygame.init()
        try:
            pygame.mixer.init()
        except pygame.error as error:
            print("Could not initialize audio: {}".format(error), flush=True)
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Table Tennis Multiplayer")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", 48)
        self.small_font = pygame.font.SysFont("arial", 24)
        self.ball_image = pygame.image.load(str(BALL_IMAGE_PATH)).convert_alpha()
        self.settings = load_settings()
        self.connection = socket.create_connection((host, port), timeout=5)
        self.connection.settimeout(None)
        self.start_music()
        self.side = None
        self.caption_side = None
        self.state = None
        self.running = True
        self.buffer = b""
        self.hit_sound = self.create_hit_sound()
        threading.Thread(target=self.network_loop, daemon=True).start()

    def create_hit_sound(self):
        sample_rate = 22050
        duration = 0.055
        frames = []
        for index in range(int(sample_rate * duration)):
            envelope = 1.0 - (index / int(sample_rate * duration))
            tone = math.sin(2 * math.pi * 900 * index / sample_rate)
            sample = int(tone * envelope * 7000)
            frames.append(struct.pack("<h", sample))
        try:
            return pygame.mixer.Sound(buffer=b"".join(frames))
        except pygame.error as error:
            print("Could not create hit sound: {}".format(error), flush=True)
            return None

    def start_music(self):
        if not MUSIC_PATH.exists():
            print("Music file not found: {}".format(MUSIC_PATH), flush=True)
            return
        try:
            pygame.mixer.music.load(str(MUSIC_PATH))
            pygame.mixer.music.set_volume(0.6)
            pygame.mixer.music.play(loops=-1)
        except pygame.error as error:
            print("Could not play music: {}".format(error), flush=True)

    def network_loop(self):
        try:
            while self.running:
                messages, self.buffer = receive_json_lines(self.buffer, self.connection)
                if messages is None:
                    break
                for message in messages:
                    if not isinstance(message, dict):
                        self.running = False
                        return
                    if message.get("type") == "assigned":
                        self.side = message["side"]
                        color_key = "{}_paddle_color".format(self.side)
                        send_json(self.connection, {
                            "type": "skin",
                            "side": self.side,
                            "color": self.settings[color_key]
                        })
                    elif message.get("type") == "state":
                        self.state = message
                        if message.get("hit_events") and self.hit_sound:
                            self.hit_sound.set_volume(0.8)
                            self.hit_sound.play()
        except (ConnectionError, OSError, ValueError):
            pass
        finally:
            self.running = False

    def direction(self):
        keys = pygame.key.get_pressed()
        if self.side == "left":
            if keys[pygame.K_w]:
                return -1
            if keys[pygame.K_s]:
                return 1
        else:
            if keys[pygame.K_UP]:
                return -1
            if keys[pygame.K_DOWN]:
                return 1
        return 0

    def run(self):
        try:
            while self.running:
                if self.side and self.side != self.caption_side:
                    pygame.display.set_caption(
                        "Table Tennis Multiplayer - {}".format(self.side.title())
                    )
                    self.caption_side = self.side

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                    elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                        if self.state and self.state.get("winner"):
                            try:
                                send_json(self.connection, {"type": "reset"})
                            except OSError:
                                self.running = False

                try:
                    send_json(self.connection, {"type": "input", "direction": self.direction()})
                except OSError:
                    self.running = False

                self.draw()
                pygame.display.flip()
                self.clock.tick(60)
        finally:
            self.running = False
            pygame.mixer.music.stop()
            self.connection.close()
            pygame.quit()

    def draw(self):
        self.screen.fill((12, 44, 32))
        pygame.draw.line(
            self.screen, (220, 220, 220),
            (WIDTH // 2, 0), (WIDTH // 2, HEIGHT), 3
        )

        if self.state:
            left_x, left_y = self.state["left"]
            right_x, right_y = self.state["right"]
            ball_x, ball_y = self.state["ball"]
            ball_angle = self.state.get("ball_angle", 0)
            left_color = tuple(self.state.get("left_color", [255, 255, 255]))
            right_color = tuple(self.state.get("right_color", [255, 255, 255]))
            pygame.draw.rect(
                self.screen, left_color,
                (left_x, left_y, PADDLE_WIDTH, PADDLE_HEIGHT)
            )
            pygame.draw.rect(
                self.screen, right_color,
                (right_x, right_y, PADDLE_WIDTH, PADDLE_HEIGHT)
            )
            rotated_ball = pygame.transform.rotate(self.ball_image, ball_angle)
            ball_rect = rotated_ball.get_rect(center=(ball_x + BALL_SIZE // 2, ball_y + BALL_SIZE // 2))
            self.screen.blit(rotated_ball, ball_rect)

            left_score = self.state["scores"]["left"]
            right_score = self.state["scores"]["right"]
            left_text = self.font.render(str(left_score), True, (255, 255, 255))
            right_text = self.font.render(str(right_score), True, (255, 255, 255))
            self.screen.blit(left_text, (WIDTH // 2 - 100, 30))
            self.screen.blit(right_text, (WIDTH // 2 + 70, 30))

            if self.state.get("winner"):
                winner = self.state["winner"].title()
                text = self.font.render("{} wins!".format(winner), True, (255, 210, 70))
                prompt = self.small_font.render("Press R to play again", True, (255, 255, 255))
                self.screen.blit(text, text.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40)))
                self.screen.blit(prompt, prompt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 20)))

        if self.side:
            label = self.small_font.render("You are {}".format(self.side), True, (180, 220, 200))
            self.screen.blit(label, (15, HEIGHT - 35))


def run_client(host=None, port=None):
    settings = load_settings()
    host = host or settings["server_host"]
    port = port or int(settings["server_port"])
    try:
        TableTennisClient(host, port).run()
    except OSError as error:
        raise RuntimeError("Could not connect to {}:{} - {}".format(host, port, error))
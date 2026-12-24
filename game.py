import json
import random
from pathlib import Path

import pygame


WIDTH = 960
HEIGHT = 540
PADDLE_WIDTH = 18
PADDLE_HEIGHT = 110
BALL_SIZE = 18
PADDLE_SPEED = 460
BALL_SPEED = 520
MAX_BALL_SPEED = 1100
BALL_SPIN_SPEED = 240

SETTINGS_PATH = Path(__file__).with_name("settings.json")
BALL_IMAGE_PATH = Path(__file__).with_name("ball.png")
MUSIC_PATH = Path(__file__).with_name("banditskiy_peterburg_25-Погоня.mp3")


def load_settings():
    default = {
        "server_host": "127.0.0.1",
        "server_port": 5050,
        "winning_score": 7,
        "left_paddle_color": [255, 255, 255],
        "right_paddle_color": [255, 255, 255]
    }
    if not SETTINGS_PATH.exists():
        save_settings(default)
        return default
    with SETTINGS_PATH.open("r", encoding="utf-8") as handle:
        settings = json.load(handle)
    return {**default, **settings}


def save_settings(settings):
    with SETTINGS_PATH.open("w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2)


def send_json(connection, payload):
    data = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    connection.sendall(data)


def receive_json_lines(buffer, connection):
    data = connection.recv(4096)
    if not data:
        return None, buffer
    buffer += data
    lines = buffer.split(b"\n")
    messages = []
    for line in lines[:-1]:
        if line:
            messages.append(json.loads(line.decode("utf-8")))
    return messages, lines[-1]


class MatchState:
    def __init__(self, winning_score=7):
        self.winning_score = winning_score
        self.paddles = {
            "left": pygame.Rect(35, HEIGHT // 2 - PADDLE_HEIGHT // 2, PADDLE_WIDTH, PADDLE_HEIGHT),
            "right": pygame.Rect(WIDTH - 35 - PADDLE_WIDTH, HEIGHT // 2 - PADDLE_HEIGHT // 2, PADDLE_WIDTH, PADDLE_HEIGHT)
        }
        self.ball = pygame.Rect(WIDTH // 2 - BALL_SIZE // 2, HEIGHT // 2 - BALL_SIZE // 2, BALL_SIZE, BALL_SIZE)
        self.ball_vx = BALL_SPEED
        self.ball_vy = random.choice((-1, 1)) * 220
        self.ball_angle = 0
        self.scores = {"left": 0, "right": 0}
        self.inputs = {"left": 0, "right": 0}
        self.winner = None
        self.hit_events = []
        self.paddle_colors = {
            "left": (255, 255, 255),
            "right": (255, 255, 255)
        }

    def set_paddle_color(self, side, color):
        if side in self.paddle_colors and isinstance(color, (list, tuple)) and len(color) == 3:
            try:
                self.paddle_colors[side] = tuple(max(0, min(255, int(channel))) for channel in color)
            except (TypeError, ValueError):
                return

    def reset_ball(self, direction=None):
        self.ball.center = (WIDTH // 2, HEIGHT // 2)
        direction = direction or random.choice((-1, 1))
        self.ball_vx = BALL_SPEED * direction
        self.ball_vy = random.choice((-1, 1)) * 220
        self.ball_angle = 0

    def reset_match(self):
        self.scores = {"left": 0, "right": 0}
        self.winner = None
        self.paddles["left"].centery = HEIGHT // 2
        self.paddles["right"].centery = HEIGHT // 2
        self.reset_ball()

    def update(self, dt):
        if self.winner:
            return

        for side in ("left", "right"):
            paddle = self.paddles[side]
            paddle.y += int(self.inputs[side] * PADDLE_SPEED * dt)
            paddle.y = max(0, min(HEIGHT - paddle.height, paddle.y))

        self.ball.x += int(self.ball_vx * dt)
        self.ball.y += int(self.ball_vy * dt)
        self.ball_angle = (self.ball_angle + BALL_SPIN_SPEED * dt) % 360

        if self.ball.top <= 0:
            self.ball.top = 0
            self.ball_vy = abs(self.ball_vy)
            self.hit_events.append("wall")
        elif self.ball.bottom >= HEIGHT:
            self.ball.bottom = HEIGHT
            self.ball_vy = -abs(self.ball_vy)
            self.hit_events.append("wall")

        for side in ("left", "right"):
            paddle = self.paddles[side]
            if self.ball.colliderect(paddle):
                offset = (self.ball.centery - paddle.centery) / (PADDLE_HEIGHT / 2)
                if side == "left" and self.ball_vx < 0:
                    self.ball.left = paddle.right
                    self.ball_vx = min(abs(self.ball_vx) + 12, MAX_BALL_SPEED)
                elif side == "right" and self.ball_vx > 0:
                    self.ball.right = paddle.left
                    self.ball_vx = -min(abs(self.ball_vx) + 12, MAX_BALL_SPEED)
                self.ball_vy = int(300 * offset)
                self.hit_events.append(side)

        if self.ball.right < 0:
            self.scores["right"] += 1
            self.reset_ball(direction=-1)
        elif self.ball.left > WIDTH:
            self.scores["left"] += 1
            self.reset_ball(direction=1)

        for side, score in self.scores.items():
            if score >= self.winning_score:
                self.winner = side
                break

    def snapshot(self):
        snapshot = {
            "type": "state",
            "ball": [self.ball.x, self.ball.y],
            "ball_angle": self.ball_angle,
            "left": [self.paddles["left"].x, self.paddles["left"].y],
            "right": [self.paddles["right"].x, self.paddles["right"].y],
            "scores": self.scores.copy(),
            "winner": self.winner,
            "hit_events": self.hit_events.copy(),
            "left_color": list(self.paddle_colors["left"]),
            "right_color": list(self.paddle_colors["right"])
        }
        self.hit_events.clear()
        return snapshot
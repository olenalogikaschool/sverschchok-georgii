import threading

import pygame

from client import run_client
from game import WIDTH, HEIGHT, load_settings, save_settings
from server import TableTennisServer


class Menu:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Table Tennis - Multiplayer")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", 38)
        self.small_font = pygame.font.SysFont("arial", 28)
        self.settings = load_settings()
        self.host_ip = self.settings["server_host"]
        self.typing_ip = False
        self.ip_text = self.host_ip

    def button(self, rect, text, hover, circular=False):
        color = (74, 160, 120) if hover else (46, 110, 82)
        if circular:
            pygame.draw.circle(self.screen, color, rect.center, rect.width // 2)
        else:
            pygame.draw.rect(self.screen, color, rect, border_radius=10)
        label = self.font.render(text, True, (255, 255, 255))
        self.screen.blit(label, label.get_rect(center=rect.center))

    def circle_contains(self, rect, position):
        dx = position[0] - rect.centerx
        dy = position[1] - rect.centery
        return dx * dx + dy * dy <= (rect.width // 2) ** 2

    def run_skins(self):
        palette = [
            (255, 255, 255),
            (255, 70, 70),
            (255, 155, 55),
            (255, 225, 70),
            (80, 220, 100),
            (70, 190, 255),
            (90, 120, 255),
            (180, 90, 255),
            (255, 105, 180),
            (80, 80, 80)
        ]
        selected_side = "left"

        while True:
            mouse = pygame.mouse.get_pos()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    save_settings(self.settings)
                    pygame.quit()
                    return False
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    save_settings(self.settings)
                    return True
                if event.type == pygame.MOUSEBUTTONDOWN:
                    left_tab = pygame.Rect(WIDTH // 2 - 330, 125, 300, 70)
                    right_tab = pygame.Rect(WIDTH // 2 + 30, 125, 300, 70)
                    if left_tab.collidepoint(event.pos):
                        selected_side = "left"
                    elif right_tab.collidepoint(event.pos):
                        selected_side = "right"

                    for index, color in enumerate(palette):
                        row = index // 5
                        column = index % 5
                        color_rect = pygame.Rect(WIDTH // 2 - 315 + column * 155, 250 + row * 100, 120, 70)
                        if color_rect.collidepoint(event.pos):
                            self.settings["{}_paddle_color".format(selected_side)] = list(color)

                    back_rect = pygame.Rect(WIDTH // 2 - 160, 455, 320, 55)
                    if back_rect.collidepoint(event.pos):
                        save_settings(self.settings)
                        return True

            self.screen.fill((12, 44, 32))
            title = self.font.render("Paddle Skins", True, (255, 255, 255))
            self.screen.blit(title, title.get_rect(center=(WIDTH // 2, 60)))

            for side, rect in (
                ("left", pygame.Rect(WIDTH // 2 - 330, 125, 300, 70)),
                ("right", pygame.Rect(WIDTH // 2 + 30, 125, 300, 70))
            ):
                hovered = rect.collidepoint(mouse)
                selected = side == selected_side
                color = (74, 160, 120) if selected else ((92, 130, 112) if hovered else (46, 110, 82))
                pygame.draw.rect(self.screen, color, rect, border_radius=10)
                label = self.font.render("{} Player".format(side.title()), True, (255, 255, 255))
                self.screen.blit(label, label.get_rect(center=rect.center))

            for index, color in enumerate(palette):
                row = index // 5
                column = index % 5
                rect = pygame.Rect(WIDTH // 2 - 315 + column * 155, 250 + row * 100, 120, 70)
                pygame.draw.rect(self.screen, color, rect, border_radius=12)
                if rect.collidepoint(mouse):
                    pygame.draw.rect(self.screen, (255, 255, 255), rect, 4, border_radius=12)

                saved_color = tuple(self.settings["{}_paddle_color".format(selected_side)])
                if saved_color == color:
                    pygame.draw.rect(self.screen, (255, 255, 255), rect.inflate(-18, -18), 4, border_radius=8)

            back_rect = pygame.Rect(WIDTH // 2 - 160, 455, 320, 55)
            self.button(back_rect, "Back", back_rect.collidepoint(mouse))

            pygame.display.flip()
            self.clock.tick(60)

    def run(self):
        host_rect = pygame.Rect(WIDTH // 2 - 370, 125, 350, 70)
        join_rect = pygame.Rect(WIDTH // 2 + 20, 125, 350, 70)
        skins_rect = pygame.Rect(WIDTH // 2 - 180, 220, 360, 70)
        ip_rect = pygame.Rect(WIDTH // 2 - 180, 315, 360, 55)

        while True:
            mouse = pygame.mouse.get_pos()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    return
                if event.type == pygame.KEYDOWN:
                    if self.typing_ip:
                        if event.key == pygame.K_BACKSPACE:
                            self.ip_text = self.ip_text[:-1]
                        elif event.key == pygame.K_RETURN:
                            self.typing_ip = False
                        elif event.key == pygame.K_ESCAPE:
                            self.typing_ip = False
                        elif len(self.ip_text) < 45:
                            if event.unicode in "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-:":
                                self.ip_text += event.unicode
                    elif event.key == pygame.K_ESCAPE:
                        pygame.quit()
                        return
                if event.type == pygame.MOUSEBUTTONDOWN:
                    if host_rect.collidepoint(event.pos):
                        server = TableTennisServer(
                            "0.0.0.0",
                            int(self.settings["server_port"]),
                            int(self.settings["winning_score"])
                        )
                        server_thread = threading.Thread(target=server.start, daemon=True)
                        server_thread.start()
                        if not server.ready.wait(timeout=2):
                            raise RuntimeError("Server did not start")
                        if server.error:
                            raise RuntimeError(
                                "Could not start server on port {}: {}".format(
                                    self.settings["server_port"], server.error
                                )
                            )
                        pygame.quit()
                        run_client("127.0.0.1", int(self.settings["server_port"]))
                        return
                    if join_rect.collidepoint(event.pos):
                        pygame.quit()
                        run_client(self.ip_text, int(self.settings["server_port"]))
                        return
                    if ip_rect.collidepoint(event.pos):
                        self.typing_ip = True
                    if skins_rect.collidepoint(event.pos):
                        if not self.run_skins():
                            return

            self.screen.fill((12, 44, 32))
            title = self.font.render("Table Tennis Multiplayer", True, (255, 255, 255))
            self.screen.blit(title, title.get_rect(center=(WIDTH // 2, 90)))
            self.button(
                host_rect,
                "Host Game",
                host_rect.collidepoint(mouse)
            )
            self.button(join_rect, "Join Game", join_rect.collidepoint(mouse))
            self.button(skins_rect, "Skins", skins_rect.collidepoint(mouse))

            pygame.draw.rect(
                self.screen, (238, 238, 238) if self.typing_ip else (180, 180, 180),
                ip_rect, border_radius=8
            )
            ip_label = self.small_font.render(
                self.ip_text or "Enter server IP",
                True, (30, 30, 30)
            )
            self.screen.blit(ip_label, ip_label.get_rect(center=ip_rect.center))

            instruction = self.small_font.render(
                "Host: W/S | Join: Arrow Keys",
                True, (205, 205, 205)
            )
            self.screen.blit(instruction, instruction.get_rect(center=(WIDTH // 2, 500)))
            pygame.display.flip()
            self.clock.tick(60)


if __name__ == "__main__":
    try:
        Menu().run()
    except RuntimeError as error:
        pygame.quit()
        print(error)
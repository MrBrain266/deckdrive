"""pygame input adapter; all calls stay on Qt's main thread."""
import os
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
import pygame


class Joystick:
    def __init__(self):
        pygame.display.init()
        pygame.joystick.init()
        self.device = None
        self.hats = []

    def devices(self):
        pygame.event.pump()
        return [(i, pygame.joystick.Joystick(i).get_name()) for i in range(pygame.joystick.get_count())]

    def select(self, index):
        self.hats = []
        if self.device:
            self.device.quit()
        self.device = None
        if index is not None:
            self.device = pygame.joystick.Joystick(index)
            self.device.init()

    def read(self, profile):
        self.hats = []
        events = pygame.event.get()
        if self.device is None:
            raise RuntimeError("Select a controller")
        for event in events:
            if event.type == pygame.JOYDEVICEREMOVED and event.instance_id == self.device.get_instance_id():
                self.device.quit()
                self.device = None
                raise RuntimeError("Controller disconnected; refresh and select again")
        if max(profile.left_axis, profile.right_axis) >= self.device.get_numaxes():
            raise RuntimeError("Axis mapping exceeds this controller's axis count")
        if profile.stop_button >= self.device.get_numbuttons():
            raise RuntimeError("E-stop button mapping exceeds this controller's button count")
        axes = [self.device.get_axis(i) for i in range(self.device.get_numaxes())]
        buttons = [i for i in range(self.device.get_numbuttons()) if self.device.get_button(i)]
        try:
            self.hats = [self.device.get_hat(i) for i in range(self.device.get_numhats())]
        except Exception:
            self.hats = None  # A camera-only input failure must not become a motor fault.
        return (axes[profile.left_axis], axes[profile.right_axis]), profile.stop_button in buttons, axes, buttons

    def identity(self):
        return self.device.get_guid() + ":" + self.device.get_name() if self.device else None

    def close(self):
        pygame.quit()

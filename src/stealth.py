import random
import time

from playwright.sync_api import BrowserContext, Locator, Page

# Patch sinyal automation umum (navigator.webdriver, chrome, plugins, dll.)
STEALTH_INIT_SCRIPT = """
(() => {
  const define = (obj, key, value) => {
    try {
      Object.defineProperty(obj, key, { get: () => value, configurable: true });
    } catch (_) {}
  };

  define(navigator, "webdriver", undefined);
  define(navigator, "languages", ["en-US", "en"]);
  define(navigator, "platform", "Win32");
  define(navigator, "hardwareConcurrency", 8);
  define(navigator, "deviceMemory", 8);

  if (!window.chrome) {
    window.chrome = { runtime: {}, loadTimes: () => ({}), csi: () => ({}) };
  }

  if (navigator.plugins && navigator.plugins.length === 0) {
    const fakePlugins = [{ name: "Chrome PDF Plugin" }, { name: "Chrome PDF Viewer" }];
    define(navigator, "plugins", fakePlugins);
  }

  const originalQuery = window.navigator.permissions?.query;
  if (originalQuery) {
    window.navigator.permissions.query = (parameters) =>
      parameters.name === "notifications"
        ? Promise.resolve({ state: Notification.permission })
        : originalQuery(parameters);
  }

  const elementDescriptor = Object.getOwnPropertyDescriptor(
    HTMLElement.prototype,
    "offsetHeight"
  );
  if (elementDescriptor) {
    Object.defineProperty(HTMLElement.prototype, "offsetHeight", {
      ...elementDescriptor,
      get: function () {
        const height = elementDescriptor.get.call(this);
        if (this.id === "modernizr") return height + Math.floor(Math.random() * 2);
        return height;
      },
    });
  }
})();
"""


PARALLEL_WINDOW_COLS = 5
PARALLEL_WINDOW_SIZE = (960, 900)


def apply_stealth_context(context: BrowserContext) -> None:
    context.add_init_script(STEALTH_INIT_SCRIPT)


def window_grid_position(slot: int) -> tuple[int, int, int, int]:
    """Posisi jendela untuk mode paralel multi-tab (grid 5 kolom)."""
    col = slot % PARALLEL_WINDOW_COLS
    row = slot // PARALLEL_WINDOW_COLS
    width, height = PARALLEL_WINDOW_SIZE
    x = col * (width - 24)
    y = row * (height - 48)
    return x, y, width, height


def parallel_viewport() -> dict[str, int]:
    width, height = PARALLEL_WINDOW_SIZE
    return {"width": width - 16, "height": height - 88}


def human_pause(min_ms: int = 80, max_ms: int = 220) -> None:
    time.sleep(random.uniform(min_ms, max_ms) / 1000)


def human_type(locator: Locator, text: str, page: Page) -> None:
    locator.click(timeout=10000)
    human_pause(120, 280)
    page.keyboard.press("Control+A")
    human_pause(40, 100)
    page.keyboard.press("Backspace")
    for char in text:
        page.keyboard.type(char, delay=random.randint(35, 110))
        if char in ".,!? " and random.random() < 0.35:
            human_pause(150, 400)
        elif random.random() < 0.04:
            human_pause(200, 500)


def human_click(locator: Locator, page: Page) -> None:
    box = locator.bounding_box()
    if box:
        x = box["x"] + box["width"] * random.uniform(0.25, 0.75)
        y = box["y"] + box["height"] * random.uniform(0.25, 0.75)
        page.mouse.move(x, y, steps=random.randint(4, 12))
        human_pause(60, 180)
    locator.click(timeout=10000)
    human_pause(100, 250)
